# -*- coding: utf-8 -*-
r"""Antigravity lifecycle hook handler for AGY Capsule · 灵动胶囊.

Exact UX contract:
1. Safe operations NEVER interrupt the user (0ms auto-allow in both foreground & background):
   - File read/edit/write inside any active workspace or conversation artifact directory.
   - Standard sandboxed commands (`BypassSandbox == False`) when `auto_allow_fg_sandbox` is enabled (default True).
2. Operations that genuinely require user approval (`BypassSandbox == True` commands, files outside workspace,
   or all commands when `auto_allow_fg_sandbox` is False):
   - When Antigravity is the active foreground window AND the request comes from the exact conversation
     (or a subagent spawned by that conversation) the user is currently viewing:
       -> NEVER pop the desktop capsule bubble; return `{"decision": "ask"}` so Antigravity shows its
          native in-chat approval prompt right in front of the user.
   - When Antigravity is NOT in the foreground (watching a movie, browsing, minimized, another app)
     OR Antigravity IS in the foreground but the user is viewing Chat A while background parallel Chat B
     requests approval:
       -> ALWAYS pop the desktop capsule approval bubble on top (Allow Once / Allow in Chat / Deny / ···).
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


def _foreground_window_state() -> tuple[bool, str]:
    """Return (antigravity_in_foreground, fg_tag).

    fg_tag is 'antigravity', 'capsule_self', 'none', or 'other:<exe>'.
    Note: if the user temporarily clicked the capsule's own floating UI while Antigravity was open,
    we check whether Antigravity is visible/unminimized right behind it.
    """
    if sys.platform != "win32":
        return False, "non_win32"
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd or user32.IsIconic(hwnd):
            return False, "none"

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
            return True, "antigravity"
        if ("Antigravity" in title or "反重力" in title) and "AGY" not in title:
            return True, "antigravity_title"
        if "AGY Capsule" in title or "AGY 审批" in title or "AGY Approval" in title:
            return False, "capsule_self"
        return False, f"other:{exe_name or title[:20]}"
    except Exception:
        return False, "err"


def _is_antigravity_in_foreground() -> bool:
    return _foreground_window_state()[0]


def _read_pbtxt_view_ms(path: Path) -> int:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        bm = _PBTXT_VIEW_BLOCK.search(text)
        if not bm:
            return 0
        sm = _PBTXT_SECONDS.search(bm.group(1))
        if not sm:
            return 0
        nm = _PBTXT_NANOS.search(bm.group(1))
        return int(sm.group(1)) * 1000 + (int(nm.group(1)) // 1_000_000 if nm else 0)
    except Exception:
        return 0


def _get_current_viewed_conversation_id(app_data: Path | None = None) -> tuple[str, str]:
    """Return (viewed_conversation_id, source_tag) using ONLY genuine user UI view signals.

    NEVER reads `active_session.json` written by PreInvocation hooks, because background
    parallel chats trigger PreInvocation on every step and would disguise themselves as foreground!
    """
    root = app_data or (Path.home() / ".gemini" / "antigravity")
    now_ms = int(time.time() * 1000)

    best_cid = ""
    best_ms = 0
    best_src = "none"

    # 1. Pure UI sidebar tab-switch signal (`host_focus.json`, ONLY written by window.sidecar.conversationId)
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

    # 2. Antigravity's native nanosecond `annotations/<cid>.pbtxt` (`last_user_view_time`)
    #    Updated ONLY when the user physically views/clicks a conversation in the client UI.
    ann_dir = root / "annotations"
    try:
        if ann_dir.is_dir():
            recent_files = sorted(
                (p for p in ann_dir.iterdir() if p.suffix == ".pbtxt" and p.is_file()),
                key=lambda p: p.stat().st_mtime_ns,
                reverse=True,
            )[:20]
            scored: list[tuple[int, int, str]] = []
            for p in recent_files:
                vms = _read_pbtxt_view_ms(p)
                if vms > 0:
                    scored.append((vms, p.stat().st_mtime_ns, p.stem.strip()))
            if scored:
                scored.sort(reverse=True)
                top_vms, _, top_cid = scored[0]
                # Only trust pbtxt winner if it's strictly newer than host_focus (and not a multi-tab batch tie)
                is_unique_winner = len(scored) == 1 or scored[0][0] > scored[1][0]
                if is_unique_winner and top_vms >= best_ms:
                    best_cid = top_cid
                    best_ms = top_vms
                    best_src = "pbtxt_view"
    except Exception:
        pass

    # 3. Brand-new conversation fallback (`new_session.json` from SessionStart within last 25s)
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


def _is_same_or_child_of_viewed(req_cid: str, viewed_cid: str, app_data: Path) -> bool:
    """True if `req_cid` is `viewed_cid` itself OR a subagent spawned by `viewed_cid`."""
    if not req_cid or not viewed_cid:
        return False
    r_low = req_cid.strip().lower()
    v_low = viewed_cid.strip().lower()
    if r_low == v_low:
        return True
    # Subagent check: if req_cid has no standalone user annotation pbtxt (or its parent is viewed_cid),
    # check whether viewed_cid's transcript spawned req_cid.
    try:
        parent_transcript = app_data / "brain" / viewed_cid / ".system_generated" / "logs" / "transcript.jsonl"
        if parent_transcript.is_file():
            raw = parent_transcript.read_text(encoding="utf-8", errors="replace")
            if r_low in raw.lower():
                return True
    except Exception:
        pass
    return False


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
    bypass_m = re.search(r'"BypassSandbox"\s*:\s*(true|false)', text, re.I)
    args: dict = {}
    if cmd_m:
        args["CommandLine"] = cmd_m.group(1)
    if sum_m:
        args["toolSummary"] = sum_m.group(1)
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
    """Keep a tiny rolling 200-line black-box log of non-trivial approval routing decisions."""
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
        if len(existing) > 200:
            existing = existing[-160:]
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
    """Direct loopback HTTP POST via http.client: completely bypasses Windows system proxy / VPN delays."""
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


_FILE_TOOL_NAMES = {
    "read_file",
    "view_file",
    "edit_file",
    "write_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}


def _norm_win_path(p: str) -> str:
    try:
        return os.path.normcase(os.path.realpath(os.path.abspath(p)))
    except Exception:
        return os.path.normcase(os.path.abspath(p))


def _is_path_inside_workspace(target_path: str, payload: dict) -> bool:
    """Return True if target_path is inside any active workspace or artifact dir (no approval needed)."""
    if not target_path:
        return True
    target_norm = _norm_win_path(target_path)
    roots: list[str] = []
    ws = payload.get("workspacePaths") or payload.get("workspace_paths") or []
    if isinstance(ws, list):
        roots.extend(str(item) for item in ws if item)
    for k in ("cwd", "artifactDirectoryPath", "artifact_directory_path"):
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


def _build_prompt_fields(tool_name: str, args: dict, lang: str = "zh") -> tuple[str, str, str]:
    en = lang == "en"
    name = (tool_name or "").strip().lower()
    if "command" in name or "shell" in name:
        summary_hint = str(args.get("toolSummary") or args.get("tool_summary") or "").strip()
        cmd = str(args.get("CommandLine") or args.get("commandLine") or args.get("command") or "").strip()
        title = "Allow this command?" if en else "允许执行此命令？"
        target = summary_hint or (cmd if len(cmd) <= 36 else cmd[:35] + "…") or ("Terminal command" if en else "终端命令")
        detail = cmd or summary_hint or tool_name
        return title, target, detail

    target_path = str(args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath") or args.get("path") or "").strip()
    if target_path:
        base = os.path.basename(target_path) or target_path
        if "read" in name or "view" in name:
            title = "Allow reading outside workspace?" if en else "允许读取工作区外文件？"
        elif "write" in name:
            title = "Allow writing outside workspace?" if en else "允许写入工作区外路径？"
        else:
            title = "Allow editing outside workspace?" if en else "允许修改工作区外文件？"
        return title, base, target_path

    return ("Allow this request?" if en else "允许执行此请求？"), tool_name, json.dumps(args, ensure_ascii=False)[:320]


def evaluate_pre_tool(
    payload: dict,
    *,
    cfg: dict | None = None,
    fg_state: tuple[bool, str] | None = None,
    viewed_info: tuple[str, str] | None = None,
    app_data: Path | None = None,
) -> tuple[str, dict, str]:
    """Pure, unit-testable routing decision for PreToolUse.

    Returns (action_kind, immediate_output_or_bridge_req, debug_note):
      - action_kind == "immediate": write `immediate_output_or_bridge_req` directly to stdout and exit.
      - action_kind == "bubble": send `immediate_output_or_bridge_req` to desktop capsule `/approval/request`.
    """
    sec = cfg if isinstance(cfg, dict) else _read_capsule_config()
    root = app_data or _resolve_app_data_dir(payload)
    tool_id, tool_name, args = _extract_tool_info(payload)
    cid = str(payload.get("conversationId") or payload.get("conversation_id") or "").strip()
    name_low = (tool_name or "").strip().lower()

    # 1. File read/edit/write inside workspace or artifact dir -> ALWAYS 0ms allow (never prompt anywhere)
    if name_low in _FILE_TOOL_NAMES:
        target_path = str(
            args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath") or args.get("path") or ""
        ).strip()
        if _is_path_inside_workspace(target_path, payload):
            return "immediate", {"decision": "allow"}, "inside_workspace_auto_allow"

    # 2. Standard sandboxed commands (`BypassSandbox == False`) -> 0ms allow in BOTH foreground & background
    #    whenever `auto_allow_fg_sandbox` is enabled (default True), matching Antigravity's sandbox design.
    is_cmd = "command" in name_low or "shell" in name_low
    bypass = bool(args.get("BypassSandbox") or args.get("bypassSandbox"))
    auto_allow_sandbox = sec.get("auto_allow_fg_sandbox", True) is not False
    if is_cmd and not bypass and auto_allow_sandbox:
        return "immediate", {"decision": "allow"}, "sandbox_cmd_auto_allow"

    # 3. Everything reaching here GENUINELY requires human approval:
    #    - `BypassSandbox == True` elevated/host commands
    #    - File operations outside active workspace
    #    - Sandboxed commands when user explicitly turned `auto_allow_fg_sandbox` OFF
    in_fg, fg_tag = fg_state if fg_state is not None else _foreground_window_state()
    viewed_cid, view_src = viewed_info if viewed_info is not None else _get_current_viewed_conversation_id(root)

    is_bg_conv = False
    if in_fg:
        if not cid or not viewed_cid:
            # Antigravity is focused and there is no distinct other chat on record -> treat as current foreground chat
            return (
                "immediate",
                {"decision": "ask"},
                f"fg_native_ask(no_distinct_cid cid={cid[:8]} viewed={viewed_cid[:8]} src={view_src})",
            )
        if _is_same_or_child_of_viewed(cid, viewed_cid, root):
            # User is looking directly at this conversation (or its parent conversation) -> native in-chat prompt!
            return (
                "immediate",
                {"decision": "ask"},
                f"fg_native_ask(same_chat cid={cid[:8]} viewed={viewed_cid[:8]} src={view_src})",
            )
        # User is in Antigravity looking at `viewed_cid`, while background parallel chat `cid` needs approval!
        is_bg_conv = True

    lang = _resolve_hook_lang(sec)
    title, target, detail = _build_prompt_fields(tool_name, args, lang=lang)
    if is_bg_conv:
        title = f"Background chat · {title}" if lang == "en" else f"后台并行对话 · {title}"

    req_body = {
        "id": tool_id,
        "toolName": tool_name,
        "title": title,
        "target": target,
        "detail": detail,
        "conversationId": cid,
        "timeout": APPROVAL_TIMEOUT_SEC,
    }
    reason_tag = (
        f"bg_parallel(cid={cid[:8]}!=viewed={viewed_cid[:8]} src={view_src})"
        if is_bg_conv
        else f"away_from_agy(fg={fg_tag} cid={cid[:8]})"
    )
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
                if route_note != "inside_workspace_auto_allow":
                    _log_decision(f"tool={data_or_out.get('decision')} | {route_note}")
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
            _, note = _post_json(
                "/event",
                {
                    "kind": "turn_stop",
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
