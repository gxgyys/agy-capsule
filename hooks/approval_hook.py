# -*- coding: utf-8 -*-
r"""Antigravity lifecycle hook handler for AGY Capsule · 灵动胶囊.

Rock-solid, zero-lag foreground/background & multi-tool routing:
1. Covers ALL tools (`matcher: "*"`), including `call_mcp_tool` (e.g. chrome-devtools),
   elevated commands (`BypassSandbox: true`), and outside-workspace file operations.
2. Safe internal / workspace-scoped operations ALWAYS auto-allow in 0ms (both foreground & background):
   - Internal agent orchestration tools (`update_focus`, `update_steps`, `send_message`, `invoke_subagent`, etc.)
   - File read/edit/write inside any active workspace or conversation artifact directory
   - Standard sandboxed commands (`BypassSandbox == False`) when `auto_allow_fg_sandbox` is enabled (default True)
3. Operations that genuinely require human approval (`call_mcp_tool`, `BypassSandbox == True`, files outside workspace,
   or commands when `auto_allow_fg_sandbox` is False):
   - Primary Ground Truth: Reads the REAL-TIME Win32 foreground window title of `Antigravity.exe`
     (which Antigravity formats directly as `"<Active Chat Title> - <Workspace>"` with 0ms lag!).
   - Resolves subagent conversation IDs back to their root parent conversation ID so parent & subagent share
     both focus identity and "Allow in Chat" session allowlists.
   - If Antigravity is the foreground window AND its real-time window title (or fresh `host_focus.json` / unique
     un-tied `.pbtxt`) matches the requesting root conversation:
       -> Yields cleanly (`{"decision": "ask"}`) to Antigravity's native in-chat approval UI.
   - Otherwise (user is in Chrome/movie/desktop, OR user is in Antigravity viewing Chat A while background Chat B
     or Chat B's subagent requests approval, OR `.pbtxt` timestamps are tied and window title doesn't match):
       -> ALWAYS pops the desktop capsule approval bubble on top!
"""

from __future__ import annotations

import ctypes
import http.client
import json
import os
import re
import sys
import time
from pathlib import Path

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = 47921
APPROVAL_TIMEOUT_SEC = 115
REPO_ROOT = Path(__file__).resolve().parent.parent
DECISION_LOG_PATH = REPO_ROOT / "logs" / "approval-decisions.log"
TRACE_ENABLED = os.environ.get("AGY_CAPSULE_HOOK_DEBUG", "").strip() in {"1", "true", "yes"}
TRACE_PATH = REPO_ROOT / "hook_trace.log"

_PBTXT_VIEW_BLOCK = re.compile(r"last_user_view_time\s*:\s*\{([^}]*)\}")
_PBTXT_SECONDS = re.compile(r"\bseconds\s*:\s*(\d+)")
_PBTXT_NANOS = re.compile(r"\bnanos\s*:\s*(\d+)")
_PBTXT_TITLE = re.compile(r'(?:^|\s)title\s*:\s*"((?:[^"\\]|\\.)*)"')

# Internal / read-only non-destructive agent tools that never require user permission prompts
_SAFE_INTERNAL_TOOLS = {
    "update_focus",
    "update_steps",
    "send_message",
    "invoke_subagent",
    "define_subagent",
    "manage_subagents",
    "manage_task",
    "schedule",
    "swarm",
    "search_web",
    "search_marketplace",
    "list_plugin_accounts",
    "list_resources",
    "read_resource",
    "find_by_name",
    "grep_search",
    "list_dir",
    "view_file_outline",
    "view_code_item",
    "read_url_content",
}

_FILE_TOOL_NAMES = {
    "read_file",
    "view_file",
    "edit_file",
    "write_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}

_NATIVE_GATED_WRITE_TOOLS = {
    "edit_file",
    "write_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}


def _decode_pbtxt_string(raw: str) -> str:
    buf = bytearray()
    i = 0
    n = len(raw)
    escapes = {"n": 10, "r": 13, "t": 9, '"': 34, "'": 39, "\\": 92}
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt in escapes:
                buf.append(escapes[nxt])
                i += 2
                continue
            if "0" <= nxt <= "7":
                j = i + 1
                while j < min(n, i + 4) and "0" <= raw[j] <= "7":
                    j += 1
                buf.append(int(raw[i + 1 : j], 8) & 0xFF)
                i = j
                continue
            if nxt in ("x", "X") and i + 3 < n:
                try:
                    buf.append(int(raw[i + 2 : i + 4], 16))
                    i += 4
                    continue
                except ValueError:
                    pass
        buf.extend(ch.encode("utf-8", errors="replace"))
        i += 1
    return buf.decode("utf-8", errors="replace").strip()


def _read_pbtxt_info(path: Path) -> tuple[int, str]:
    """Return (view_ms, decoded_title) from `annotations/<cid>.pbtxt`."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        vms = 0
        bm = _PBTXT_VIEW_BLOCK.search(text)
        if bm:
            sm = _PBTXT_SECONDS.search(bm.group(1))
            if sm:
                nm = _PBTXT_NANOS.search(bm.group(1))
                vms = int(sm.group(1)) * 1000 + (int(nm.group(1)) // 1_000_000 if nm else 0)
        tm = _PBTXT_TITLE.search(text)
        title = _decode_pbtxt_string(tm.group(1)) if tm else ""
        return vms, title
    except Exception:
        return 0, ""


def _resolve_app_data_dir(payload: dict | None = None) -> Path:
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", "").strip()
    if env_dir:
        p = Path(env_dir)
        if p.is_dir():
            return p
    if isinstance(payload, dict):
        for key in ("artifactDirectoryPath", "transcriptPath"):
            val = str(payload.get(key) or "").strip()
            if not val:
                continue
            cur = Path(val)
            for _ in range(8):
                if cur.name.lower() == "brain" and cur.parent.is_dir():
                    return cur.parent
                if cur.parent == cur:
                    break
                cur = cur.parent
    return Path.home() / ".gemini" / "antigravity"


def _foreground_window_state() -> tuple[bool, str, str]:
    """Return (antigravity_in_foreground, fg_tag, fg_window_title)."""
    if sys.platform != "win32":
        return False, "non_win32", ""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd or user32.IsIconic(hwnd):
            return False, "none", ""

        exe_name = ""
        pid_val = ctypes.c_ulong(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
        pid = int(pid_val.value)
        if pid > 0:
            hproc = kernel32.OpenProcess(0x1000, False, pid)
            if hproc:
                try:
                    size = ctypes.c_ulong(520)
                    pbuf = ctypes.create_unicode_buffer(520)
                    if kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(size)):
                        exe_name = os.path.basename(pbuf.value).lower()
                finally:
                    kernel32.CloseHandle(hproc)

        title = ""
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            tbuf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, tbuf, length + 1)
            title = tbuf.value or ""

        if "antigravity" in exe_name:
            return True, "antigravity", title
        if ("Antigravity" in title or "反重力" in title) and "AGY" not in title:
            return True, "antigravity_title", title
        if "AGY Capsule" in title or "AGY 审批" in title or "AGY Approval" in title:
            return False, "capsule_self", title
        return False, f"other:{exe_name or title[:20]}", title
    except Exception:
        return False, "err", ""


def _is_antigravity_in_foreground() -> bool:
    return _foreground_window_state()[0]


def _extract_chat_prefix_from_win_title(win_title: str) -> str:
    """Extract the active chat title prefix from Antigravity's Win32 window title.

    Antigravity formats its window title as:
      `"<Chat Title> - <Workspace Name>"` (truncated with `...` when long)
    or simply `"Antigravity"` when on an empty welcome tab.
    """
    raw = (win_title or "").strip()
    if not raw:
        return ""
    if raw.lower() in {"antigravity", "google antigravity"} or raw == "反重力":
        return ""
    head = raw.split(" - ", 1)[0].strip()
    head = head.rstrip(".…").strip()
    if head.lower() in {"antigravity", "google antigravity"} or head == "反重力":
        return ""
    return head


def _titles_match(win_chat_prefix: str, conv_title: str) -> bool:
    """True when the foreground window's chat title prefix matches `conv_title`."""
    a = re.sub(r"\s+", " ", (win_chat_prefix or "").strip()).lower()
    b = re.sub(r"\s+", " ", (conv_title or "").strip().rstrip(".…")).lower()
    if len(a) < 2 or len(b) < 2:
        return False
    cmp_len = min(len(a), len(b), 18)
    if cmp_len < 2:
        return False
    return a[:cmp_len] == b[:cmp_len] or a.startswith(b) or b.startswith(a)


def _read_transcript_first_title(app_data: Path, cid: str) -> str:
    try:
        p = app_data / "brain" / cid / ".system_generated" / "logs" / "transcript.jsonl"
        if not p.is_file():
            return ""
        with p.open("r", encoding="utf-8", errors="replace") as fh:
            for _ in range(6):
                line = fh.readline()
                if not line:
                    break
                if '"USER_INPUT"' in line:
                    obj = json.loads(line)
                    content = str(obj.get("content") or "")
                    m = re.search(r"<USER_REQUEST>([\s\S]*?)</USER_REQUEST>", content, re.I)
                    body = re.sub(r"<[^>]+>", " ", m.group(1) if m else content)
                    body = re.sub(r"\s+", " ", body).strip()
                    if body:
                        return body[:48]
    except Exception:
        pass
    return ""


def _resolve_root_conversation_id(cid: str, app_data: Path) -> str:
    """If `cid` is a subagent (no `.pbtxt` of its own), find the parent main conversation that spawned it."""
    clean = (cid or "").strip()
    if not clean:
        return ""
    ann_file = app_data / "annotations" / f"{clean}.pbtxt"
    if ann_file.is_file():
        return clean
    brain_dir = app_data / "brain"
    ann_dir = app_data / "annotations"
    if not ann_dir.is_dir() or not brain_dir.is_dir():
        return clean
    needle = clean.lower()
    try:
        recent_mains = sorted(
            (p.stem for p in ann_dir.iterdir() if p.suffix == ".pbtxt" and p.is_file()),
            key=lambda stem: (ann_dir / f"{stem}.pbtxt").stat().st_mtime_ns,
            reverse=True,
        )[:15]
        for main_cid in recent_mains:
            tp = brain_dir / main_cid / ".system_generated" / "logs" / "transcript.jsonl"
            if tp.is_file():
                try:
                    if needle in tp.read_text(encoding="utf-8", errors="replace").lower():
                        return main_cid
                except Exception:
                    continue
    except Exception:
        pass
    return clean


def _get_current_viewed_conversation_id(
    app_data: Path | None = None,
    *,
    fg_win_title: str = "",
) -> tuple[str, str]:
    """Determine (viewed_root_cid, source_tag) with 0ms window-title priority."""
    root = app_data or (Path.home() / ".gemini" / "antigravity")
    now_ms = int(time.time() * 1000)
    ann_dir = root / "annotations"

    pbtxt_entries: list[tuple[int, int, str, str]] = []  # (view_ms, mtime_ns, cid, title)
    if ann_dir.is_dir():
        try:
            recent_files = sorted(
                (p for p in ann_dir.iterdir() if p.suffix == ".pbtxt" and p.is_file()),
                key=lambda p: p.stat().st_mtime_ns,
                reverse=True,
            )[:24]
            for p in recent_files:
                vms, title = _read_pbtxt_info(p)
                pbtxt_entries.append((vms, p.stat().st_mtime_ns, p.stem.strip(), title))
        except Exception:
            pass

    # 1. REAL-TIME GROUND TRUTH: Match Antigravity's live Win32 window title (`"<Chat Title> - <Workspace>"`)!
    #    Zero lag, completely immune to delayed/batched `.pbtxt` disk flushes and multi-window ambiguity!
    win_prefix = _extract_chat_prefix_from_win_title(fg_win_title)
    if win_prefix:
        matched_cids: list[tuple[int, str]] = []
        for vms, mtime_ns, cid, title in pbtxt_entries:
            eff_title = title or _read_transcript_first_title(root, cid)
            if eff_title and _titles_match(win_prefix, eff_title):
                matched_cids.append((vms or (mtime_ns // 1_000_000), cid))
        if matched_cids:
            matched_cids.sort(reverse=True)
            return matched_cids[0][1], f"win_title({win_prefix[:12]})"
        # Window has a specific chat title, and NONE of the known `.pbtxt` chats matched it ->
        # could be a brand-new untitled session, check `new_session.json`; otherwise definitely NOT any old background chat!
        try:
            new_p = root / "sidecar_data" / "agy-capsule" / "new_session.json"
            if new_p.is_file():
                data = json.loads(new_p.read_text(encoding="utf-8", errors="replace"))
                ncid = str(data.get("conversationId") or "").strip()
                nms = int(data.get("updatedMs") or 0)
                if ncid and (now_ms - nms) <= 30_000:
                    return ncid, "win_title_new_session"
        except Exception:
            pass
        return "__OTHER_FOREGROUND_CHAT__", f"win_title_other({win_prefix[:12]})"

    # 2. Pure UI sidebar tab-switch signal (`host_focus.json`, written every 500ms when sidebar pane is open)
    best_cid = ""
    best_ms = 0
    best_src = "none"
    try:
        host_p = root / "sidecar_data" / "agy-capsule" / "host_focus.json"
        if host_p.is_file():
            data = json.loads(host_p.read_text(encoding="utf-8", errors="replace"))
            cid = str(data.get("conversationId") or "").strip()
            ms = int(data.get("updatedMs") or 0)
            if cid and ms > 0 and (now_ms - ms) <= 7_200_000:
                best_cid = cid
                best_ms = ms
                best_src = "host_focus"
    except Exception:
        pass

    # 3. Unique un-tied `.pbtxt` view timestamp winner
    scored = [(vms, mtime_ns, cid) for vms, mtime_ns, cid, _ in pbtxt_entries if vms > 0]
    if scored:
        scored.sort(reverse=True)
        is_unique_winner = len(scored) == 1 or scored[0][0] > scored[1][0]
        if is_unique_winner and scored[0][0] >= best_ms:
            best_cid = scored[0][2]
            best_ms = scored[0][0]
            best_src = "pbtxt_view"
        elif not is_unique_winner and not best_cid:
            # `.pbtxt` timestamps are tied (batched flush by Antigravity)! Break tie using `lastUserInputTime` in `capsule_live.json`
            tied_top_vms = scored[0][0]
            tied_cids = {cid for vms, _, cid in scored if vms == tied_top_vms}
            try:
                live_p = root / "sidecar_data" / "agy-capsule" / "capsule-bridge" / "data" / "capsule_live.json"
                if live_p.is_file():
                    ldata = json.loads(live_p.read_text(encoding="utf-8", errors="replace"))
                    best_inp_cid = ""
                    best_inp_str = ""
                    for c in ldata.get("conversations") or []:
                        ccid = str(c.get("conversationId") or "")
                        inp = str(c.get("lastUserInputTime") or "")
                        if ccid in tied_cids and inp > best_inp_str:
                            best_inp_str = inp
                            best_inp_cid = ccid
                    if best_inp_cid:
                        return best_inp_cid, "pbtxt_tie_broken_by_input"
            except Exception:
                pass
            return "__AMBIGUOUS_TIED_CHATS__", "pbtxt_tied"

    # 4. Brand-new conversation fallback (`new_session.json` from SessionStart within last 25s)
    try:
        new_p = root / "sidecar_data" / "agy-capsule" / "new_session.json"
        if new_p.is_file():
            data = json.loads(new_p.read_text(encoding="utf-8", errors="replace"))
            cid = str(data.get("conversationId") or "").strip()
            ms = int(data.get("updatedMs") or 0)
            if cid and (now_ms - ms) <= 25_000 and ms > best_ms:
                best_cid = cid
                best_ms = ms
                best_src = "session_start"
    except Exception:
        pass

    return best_cid, best_src


def _parse_stdin_json(raw: str) -> dict:
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        pass
    try:
        fixed = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", text)
        obj = json.loads(fixed, strict=False)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        pass
    try:
        fixed2 = re.sub(r'(?<!\\)\\(?!["\\])', r"\\\\", text)
        obj = json.loads(fixed2, strict=False)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        pass
    fallback: dict = {}
    for key in ("conversationId", "hookEventName"):
        m = re.search(rf'"{key}"\s*:\s*"([^"]*)"', text)
        if m:
            fallback[key] = m.group(1)
    tc_name = re.search(r'"toolCall"\s*:\s*\{[^{}]*?"name"\s*:\s*"([^"]+)"', text)
    tc_id = re.search(r'"toolCall"\s*:\s*\{[^{}]*?"id"\s*:\s*"([^"]+)"', text)
    cmd_m = re.search(r'"CommandLine"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
    sum_m = re.search(r'"toolSummary"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
    srv_m = re.search(r'"ServerName"\s*:\s*"([^"]+)"', text)
    mtool_m = re.search(r'"ToolName"\s*:\s*"([^"]+)"', text)
    bypass_m = re.search(r'"BypassSandbox"\s*:\s*(true|false)', text, re.I)
    args: dict = {}
    if cmd_m:
        args["CommandLine"] = cmd_m.group(1)
    if sum_m:
        args["toolSummary"] = sum_m.group(1)
    if srv_m:
        args["ServerName"] = srv_m.group(1)
    if mtool_m:
        args["ToolName"] = mtool_m.group(1)
    if bypass_m:
        args["BypassSandbox"] = bypass_m.group(1).lower() == "true"
    if tc_name or args:
        fallback["toolCall"] = {
            "id": tc_id.group(1) if tc_id else "",
            "name": tc_name.group(1) if tc_name else "run_command",
            "args": args,
        }
    return fallback


def _log_decision(line: str) -> None:
    try:
        DECISION_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        entry = f"{ts} | {line}\n"
        existing: list[str] = []
        if DECISION_LOG_PATH.is_file():
            try:
                existing = DECISION_LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            except Exception:
                existing = []
        existing.append(entry)
        if len(existing) > 220:
            existing = existing[-180:]
        DECISION_LOG_PATH.write_text("".join(existing), encoding="utf-8")
    except Exception:
        pass


def _trace(stage: str, mode: str, extra: dict | None = None) -> None:
    if not TRACE_ENABLED:
        return
    try:
        rec = {"ts": round(time.time(), 2), "stage": stage, "mode": mode}
        if extra:
            rec.update(extra)
        with TRACE_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _post_json(path: str, payload: dict, timeout: float) -> tuple[dict | None, str]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    conn: http.client.HTTPConnection | None = None
    try:
        conn = http.client.HTTPConnection(BRIDGE_HOST, BRIDGE_PORT, timeout=timeout)
        conn.request(
            "POST",
            path,
            body=body,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Content-Length": str(len(body)),
                "Connection": "close",
            },
        )
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw)
        return (parsed if isinstance(parsed, dict) else None), "ok"
    except Exception as exc:
        return None, f"{type(exc).__name__}:{exc}"
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _extract_tool_info(payload: dict) -> tuple[str, str, dict]:
    tc = payload.get("toolCall") or payload.get("tool_call") or {}
    if not isinstance(tc, dict):
        tc = {}
    tool_id = str(tc.get("id") or payload.get("toolCallId") or payload.get("stepIdx") or "")
    tool_name = str(tc.get("name") or payload.get("toolName") or payload.get("tool_name") or "run_command")
    args = tc.get("args") or tc.get("arguments") or payload.get("args") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {"raw": args}
    if not isinstance(args, dict):
        args = {}
    return tool_id, tool_name, args


def _norm_win_path(p: str) -> str:
    try:
        return os.path.normcase(os.path.realpath(os.path.abspath(p)))
    except Exception:
        return os.path.normcase(os.path.abspath(p))


def _is_path_inside_workspace(
    target_path: str,
    payload: dict,
    *,
    for_write: bool = False,
    args: dict | None = None,
) -> bool:
    if not target_path:
        return True
    target_norm = _norm_win_path(target_path)
    roots: list[str] = []
    ws = payload.get("workspacePaths") or payload.get("workspace_paths") or []
    if isinstance(ws, list):
        roots.extend(str(item) for item in ws if item)
    if not for_write:
        for k in ("cwd", "artifactDirectoryPath", "artifact_directory_path"):
            val = payload.get(k)
            if isinstance(val, str) and val.strip():
                roots.append(val.strip())
    else:
        # Antigravity only auto-allows writes inside artifactDirectoryPath when ArtifactMetadata is set
        # and NOT inside `scratch/` (non-artifact scratch scripts always trigger a native prompt!).
        has_artifact_meta = bool((args or {}).get("ArtifactMetadata") or (args or {}).get("artifactMetadata"))
        norm_parts = {part.lower() for part in Path(target_norm).parts}
        if has_artifact_meta and "scratch" not in norm_parts:
            for k in ("artifactDirectoryPath", "artifact_directory_path"):
                val = payload.get(k)
                if isinstance(val, str) and val.strip():
                    roots.append(val.strip())
    for root in roots:
        root_norm = _norm_win_path(root)
        try:
            if os.path.commonpath([target_norm, root_norm]) == root_norm:
                return True
        except ValueError:
            continue
    return False


def _read_capsule_config() -> dict:
    try:
        cfg_path = REPO_ROOT / "config.json"
        if cfg_path.is_file():
            data = json.loads(cfg_path.read_text(encoding="utf-8", errors="replace"))
            sec = data.get("capsule") if isinstance(data, dict) else None
            if isinstance(sec, dict):
                return sec
    except Exception:
        pass
    return {}


def _resolve_hook_lang(cfg: dict | None = None) -> str:
    try:
        sec = cfg if isinstance(cfg, dict) else _read_capsule_config()
        pref = str(sec.get("language") or "auto").strip().lower()
        if pref in {"zh", "zh-cn", "zh_cn"}:
            return "zh"
        if pref in {"en", "en-us", "en_us"}:
            return "en"
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            lang_id = int(ctypes.windll.kernel32.GetUserDefaultUILanguage() or 0)
            if (lang_id & 0x3FF) == 0x04:
                return "zh"
            if lang_id > 0:
                return "en"
        except Exception:
            pass
    return "en"


def _build_prompt_fields(tool_name: str, args: dict, lang: str = "zh") -> tuple[str, str, str, str]:
    """Return (title, target, detail, session_key)."""
    en = lang == "en"
    name = (tool_name or "").strip().lower()

    if name == "call_mcp_tool":
        srv = str(args.get("ServerName") or args.get("serverName") or args.get("server_name") or "mcp").strip()
        mtool = str(args.get("ToolName") or args.get("toolName") or args.get("tool_name") or "").strip()
        margs = args.get("Arguments") if "Arguments" in args else args.get("arguments", {})
        title = "Allow external MCP tool?" if en else "允许调用外部扩展工具？"
        target = f"{srv} · {mtool}" if mtool else srv
        detail = json.dumps(margs, ensure_ascii=False)[:380] if margs else target
        # Group "Allow in Chat" by MCP server so one click approves all steps of e.g. chrome-devtools in this chat!
        return title, target, detail, f"mcp:{srv.lower()}"

    if "command" in name or "shell" in name:
        summary_hint = str(args.get("toolSummary") or args.get("tool_summary") or "").strip()
        cmd = str(args.get("CommandLine") or args.get("commandLine") or args.get("command") or "").strip()
        title = "Allow this command?" if en else "允许执行此命令？"
        target = summary_hint or (cmd if len(cmd) <= 36 else cmd[:35] + "…") or ("Terminal command" if en else "终端命令")
        detail = cmd or summary_hint or tool_name
        return title, target, detail, name

    target_path = str(args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath") or args.get("path") or "").strip()
    if target_path:
        base = os.path.basename(target_path) or target_path
        if "read" in name or "view" in name:
            title = "Allow reading outside workspace?" if en else "允许读取工作区外文件？"
        elif "write" in name:
            title = "Allow writing outside workspace?" if en else "允许写入工作区外路径？"
        else:
            title = "Allow editing outside workspace?" if en else "允许修改工作区外文件？"
        return title, base, target_path, name

    return ("Allow this request?" if en else "允许执行此请求？"), tool_name, json.dumps(args, ensure_ascii=False)[:320], name


def evaluate_pre_tool(
    payload: dict,
    *,
    cfg: dict | None = None,
    fg_state: tuple[bool, str, str] | tuple[bool, str] | None = None,
    viewed_info: tuple[str, str] | None = None,
    app_data: Path | None = None,
) -> tuple[str, dict, str]:
    """Pure, unit-testable routing decision for PreToolUse."""
    sec = cfg if isinstance(cfg, dict) else _read_capsule_config()
    root = app_data or _resolve_app_data_dir(payload)
    tool_id, tool_name, args = _extract_tool_info(payload)
    raw_cid = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    name_low = (tool_name or "").strip().lower()

    # 1. Safe internal / read-only non-file agent orchestration tools -> 0ms allow
    if name_low in _SAFE_INTERNAL_TOOLS:
        return "immediate", {"decision": "allow"}, f"safe_internal({name_low})"

    # Special case: `ask_question` renders a multi-choice card in the chat pane (cannot be answered in 4-pill bubble).
    # Always allow immediately in 0ms, AND if the user is NOT viewing that chat right now, pop a persistent
    # one-click handoff bubble on the desktop capsule so the user never misses the question!
    if name_low == "ask_question":
        if fg_state is None:
            in_fg, fg_tag, fg_win_title = _foreground_window_state()
        elif len(fg_state) == 2:
            in_fg, fg_tag = fg_state
            fg_win_title = ""
        else:
            in_fg, fg_tag, fg_win_title = fg_state
        root_cid = _resolve_root_conversation_id(raw_cid, root)
        viewed_cid, view_src = (
            viewed_info
            if viewed_info is not None
            else _get_current_viewed_conversation_id(root, fg_win_title=fg_win_title if in_fg else "")
        )
        if in_fg and root_cid and viewed_cid and root_cid.lower() == viewed_cid.lower():
            return "immediate", {"decision": "allow"}, f"ask_question_fg_same({root_cid[:8]})"
        q_text = ""
        qs = args.get("questions")
        if isinstance(qs, list) and qs and isinstance(qs[0], dict):
            q_text = str(qs[0].get("question") or "").strip()
        return (
            "handoff_allow",
            {
                "kind": "handoff",
                "subKind": "ask_question",
                "target": q_text,
                "conversationId": root_cid or raw_cid,
            },
            f"ask_question_bg_handoff(root={root_cid[:8]} fg={fg_tag} src={view_src})",
        )

    # 2. File read/edit/write inside workspace (or genuine Artifact) -> ALWAYS 0ms allow
    if name_low in _FILE_TOOL_NAMES:
        target_path = str(
            args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath") or args.get("path") or ""
        ).strip()
        is_write = name_low in _NATIVE_GATED_WRITE_TOOLS
        if _is_path_inside_workspace(target_path, payload, for_write=is_write, args=args):
            return "immediate", {"decision": "allow"}, "inside_workspace_auto_allow"

    # 3. Standard sandboxed commands (`BypassSandbox == False`) -> 0ms allow in BOTH foreground & background
    #    whenever `auto_allow_fg_sandbox` is enabled (default True)
    is_cmd = "command" in name_low or "shell" in name_low
    bypass = bool(args.get("BypassSandbox") or args.get("bypassSandbox"))
    auto_allow_sandbox = sec.get("auto_allow_fg_sandbox", True) is not False
    if is_cmd and not bypass and auto_allow_sandbox:
        return "immediate", {"decision": "allow"}, "sandbox_cmd_auto_allow"

    # 4. Everything reaching here GENUINELY requires human approval (`call_mcp_tool`, `BypassSandbox=True`,
    #    outside-workspace file access, or commands when `auto_allow_fg_sandbox=False`).
    if fg_state is None:
        in_fg, fg_tag, fg_win_title = _foreground_window_state()
    elif len(fg_state) == 2:
        in_fg, fg_tag = fg_state
        fg_win_title = ""
    else:
        in_fg, fg_tag, fg_win_title = fg_state

    root_cid = _resolve_root_conversation_id(raw_cid, root)
    if viewed_info is not None:
        viewed_cid, view_src = viewed_info
    else:
        viewed_cid, view_src = _get_current_viewed_conversation_id(root, fg_win_title=fg_win_title if in_fg else "")

    is_bg_conv = False
    if in_fg:
        if root_cid and viewed_cid and root_cid.lower() == viewed_cid.lower():
            # Confirmed 100%: user is actively viewing THIS exact conversation (or its parent) in the foreground window!
            return (
                "immediate",
                {"decision": "ask"},
                f"fg_native_ask(same_chat root={root_cid[:8]} raw={raw_cid[:8]} src={view_src})",
            )
        if not viewed_cid:
            # Only yield when there is genuinely zero multi-chat ambiguity (e.g. very first chat on a clean install)
            ann_dir = root / "annotations"
            pbtxt_count = len(list(ann_dir.glob("*.pbtxt"))) if ann_dir.is_dir() else 0
            if pbtxt_count <= 1:
                return (
                    "immediate",
                    {"decision": "ask"},
                    f"fg_native_ask(single_chat_install root={root_cid[:8]})",
                )
        # Either `viewed_cid` is another chat, `__OTHER_FOREGROUND_CHAT__`, or `__AMBIGUOUS_TIED_CHATS__`:
        # NEVER silently drop a background approval — pop the desktop capsule bubble!
        is_bg_conv = True

    lang = _resolve_hook_lang(sec)
    title, target, detail, session_key = _build_prompt_fields(tool_name, args, lang=lang)
    if is_bg_conv:
        title = f"Background chat · {title}" if lang == "en" else f"后台并行对话 · {title}"

    reason_tag = (
        f"bg_parallel(root={root_cid[:8]} raw={raw_cid[:8]} viewed={viewed_cid[:12]} src={view_src})"
        if is_bg_conv
        else f"away_from_agy(fg={fg_tag} root={root_cid[:8]} raw={raw_cid[:8]})"
    )

    # Outside-workspace/scratch file writes AND elevated BypassSandbox commands always trigger Antigravity's
    # built-in engine confirmation even after PreToolUse returns "allow". Hand off in 0ms + pop a persistent
    # click-to-jump bubble (cancelled automatically via PostToolUse if already in "Always Allow" cache).
    if name_low in _NATIVE_GATED_WRITE_TOOLS or (is_cmd and bypass):
        sub_kind = "native_write" if name_low in _NATIVE_GATED_WRITE_TOOLS else "native_cmd"
        return (
            "handoff_ask",
            {
                "id": tool_id,
                "kind": "handoff",
                "subKind": sub_kind,
                "target": target,
                "conversationId": root_cid or raw_cid,
            },
            f"{sub_kind}_handoff | {reason_tag}",
        )

    req_body = {
        "id": tool_id,
        "toolName": tool_name,
        "title": title,
        "target": target,
        "detail": detail,
        "conversationId": root_cid or raw_cid,
        "sessionKey": session_key,
        "timeout": APPROVAL_TIMEOUT_SEC,
    }
    return "bubble", req_body, reason_tag


def main() -> None:
    mode = (sys.argv[1] if len(sys.argv) > 1 else "").strip().lower()
    _trace("enter", mode, {"cwd": os.getcwd()})
    out: dict = {"decision": "ask"} if mode == "pre_tool" else {}
    note = ""
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = _parse_stdin_json(raw)

        if not mode:
            ev = str(payload.get("hookEventName") or "").lower()
            if "pretool" in ev:
                mode = "pre_tool"
                out = {"decision": "ask"}
            elif "posttool" in ev:
                mode = "post_tool"
            elif "stop" in ev:
                mode = "stop"
            elif "preinvocation" in ev:
                mode = "pre_inv"

        if mode == "pre_tool":
            action, data_or_out, route_note = evaluate_pre_tool(payload)
            if action == "immediate":
                out = data_or_out
                note = route_note
                if not route_note.startswith(("inside_workspace_auto_allow", "safe_internal(", "ask_question_fg_same(")):
                    _log_decision(f"tool={data_or_out.get('decision')} | {route_note}")
            elif action == "handoff_allow":
                out = {"decision": "allow"}
                _, err = _post_json("/event", data_or_out, timeout=0.35)
                note = f"handoff({err}) | {route_note}"
                _log_decision(f"tool=ask_question target={data_or_out.get('target')!r} | {note}")
            elif action == "handoff_ask":
                out = {"decision": "ask"}
                _, err = _post_json("/event", data_or_out, timeout=0.35)
                note = f"handoff_ask({err}) | {route_note}"
                _log_decision(
                    f"tool={data_or_out.get('subKind')} target={data_or_out.get('target')!r} | {note}"
                )
            else:
                _trace("pre_tool_send", mode, {"req": data_or_out, "route": route_note})
                resp, err = _post_json(
                    "/approval/request",
                    data_or_out,
                    timeout=float(APPROVAL_TIMEOUT_SEC + 8),
                )
                if resp and resp.get("decision") in {"allow", "deny", "ask", "force_ask"}:
                    out = {"decision": resp["decision"]}
                    if resp.get("reason"):
                        out["reason"] = str(resp["reason"])
                    note = f"bubble->{resp.get('decision')} | {route_note}"
                else:
                    out = {"decision": "ask"}
                    note = f"bubble_err({err})->ask | {route_note}"
                _log_decision(f"tool={data_or_out.get('toolName')} target={data_or_out.get('target')!r} | {note}")

        elif mode == "post_tool":
            tool_id, _, _ = _extract_tool_info(payload)
            if tool_id:
                _, note = _post_json("/event", {"kind": "tool_done", "id": tool_id}, timeout=0.35)

        elif mode == "stop":
            raw_cid = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
            app_root = _resolve_app_data_dir(payload)
            ann_dir = app_root / "annotations"
            is_subagent = bool(raw_cid and ann_dir.is_dir() and not (ann_dir / f"{raw_cid}.pbtxt").is_file())
            if payload.get("fullyIdle") is False:
                root_cid = _resolve_root_conversation_id(raw_cid, app_root) if is_subagent else raw_cid
                _, note = _post_json(
                    "/event",
                    {"kind": "bg_task_active", "conversationId": root_cid or raw_cid},
                    timeout=0.35,
                )
            elif not is_subagent:
                _, note = _post_json(
                    "/event",
                    {
                        "kind": "turn_stop",
                        "conversationId": raw_cid,
                        "terminationReason": str(payload.get("terminationReason") or ""),
                    },
                    timeout=0.35,
                )

        elif mode == "pre_inv":
            _, note = _post_json("/event", {"kind": "turn_start"}, timeout=0.30)
    except Exception as exc:
        note = f"exc:{exc}"
        out = {"decision": "ask"} if mode == "pre_tool" else {}
        if mode == "pre_tool":
            _log_decision(f"EXCEPTION | {note}")

    _trace("exit", mode, {"note": note, "out": out})
    sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
