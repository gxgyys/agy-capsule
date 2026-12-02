# -*- coding: utf-8 -*-
"""Local loopback HTTP bridge for Antigravity tool approval & stop hooks.

Listens strictly on 127.0.0.1:47921 so hooks can:
  - POST /approval/request -> checks per-conversation allowlist; if not yet
    allowed, displays the capsule approval bubble and blocks until the user
    clicks 允许本次 / 本对话允许 / 拒绝 / 回主窗口 (or timeout).
  - POST /event            -> notifies tool completion, turn start, or Stop.
  - GET  /health           -> fast liveness check.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from .i18n import tr

LOGGER = logging.getLogger(__name__)

APPROVAL_HOST = "127.0.0.1"
APPROVAL_PORT = 47921


@dataclass
class ApprovalRequest:
    request_id: str
    tool_name: str
    title: str        # Top muted line, e.g. "允许写入此路径？"
    target: str       # Main white line, e.g. "custom_capsule_prototype.html"
    detail: str       # Full command / path shown when clicking ···
    conversation_id: str = ""
    session_key: str = ""


_SELF_PID = os.getpid()


def _hwnd_process_info(hwnd: int) -> tuple[int, str, str]:
    """Return (pid, exe_basename_lower, window_title) for a Windows HWND."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    pid_val = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_val))
    pid = int(pid_val.value)

    title = ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length > 0:
        tbuf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, tbuf, length + 1)
        title = tbuf.value or ""

    exe_name = ""
    if pid > 0:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if hproc:
            try:
                size = ctypes.c_ulong(520)
                pbuf = ctypes.create_unicode_buffer(520)
                if kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(size)):
                    exe_name = os.path.basename(pbuf.value).lower()
            finally:
                kernel32.CloseHandle(hproc)
    return pid, exe_name, title


def _is_antigravity_window(pid: int, exe_name: str, title: str) -> bool:
    if not pid or pid == _SELF_PID:
        return False
    if exe_name and "antigravity" in exe_name:
        return True
    if title and ("Antigravity" in title or "反重力" in title) and "AGY" not in title:
        return True
    return False


def is_antigravity_in_foreground() -> bool:
    """Return True if the Antigravity desktop client is currently the active foreground window."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd or user32.IsIconic(hwnd):
            return False
        pid, exe_name, title = _hwnd_process_info(int(hwnd))
        return _is_antigravity_window(pid, exe_name, title)
    except Exception:
        LOGGER.debug("is_antigravity_in_foreground failed", exc_info=True)
        return False


_WIN32_READY = False


def _ensure_win32_types() -> None:
    global _WIN32_READY
    if _WIN32_READY or os.name != "nt":
        return
    try:
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = ctypes.c_bool
        user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.ShowWindow.restype = ctypes.c_bool
        _WIN32_READY = True
    except Exception:
        LOGGER.debug("_ensure_win32_types failed", exc_info=True)


def raise_window_topmost_no_activate(hwnd: int, *, ensure_visible: bool = False) -> bool:
    """Bring a floating tool window above fullscreen video/apps without stealing focus."""
    if not hwnd or os.name != "nt":
        return False
    try:
        _ensure_win32_types()
        user32 = ctypes.windll.user32
        HWND_TOPMOST = ctypes.c_void_p(-1)
        SW_SHOWNOACTIVATE = 4
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        SWP_SHOWWINDOW = 0x0040
        h = ctypes.c_void_p(int(hwnd))
        if ensure_visible:
            user32.ShowWindow(h, SW_SHOWNOACTIVATE)
        ok = bool(
            user32.SetWindowPos(
                h,
                HWND_TOPMOST,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
            )
        )
        return ok
    except Exception:
        LOGGER.debug("raise_window_topmost_no_activate failed", exc_info=True)
        return False


def bring_antigravity_to_front(*, conversation_id: str = "", title_hint: str = "") -> bool:
    """Bring the target Antigravity desktop window / conversation to the foreground on Windows."""
    cid = (conversation_id or "").strip()
    hint = (title_hint or "").strip().lower()
    # 1. If a specific conversation UUID is known, ask Antigravity's registered URI handler to focus it
    if cid and os.name == "nt":
        try:
            os.startfile(f"antigravity://conversation/{cid}")  # type: ignore[attr-defined]
        except Exception:
            LOGGER.debug("antigravity URI open skipped", exc_info=True)
    # 2. Also explicitly restore & foreground the matching Antigravity Win32 window
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        candidates: list[tuple[int, int]] = []  # (priority, hwnd)

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def enum_cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid, exe_name, title = _hwnd_process_info(int(hwnd))
            if not _is_antigravity_window(pid, exe_name, title):
                return True
            prio = 0
            if "antigravity" in exe_name:
                prio += 10
            if title:
                prio += 5
                low_title = title.lower()
                if hint and (hint in low_title or hint[:12] in low_title):
                    prio += 50
            candidates.append((prio, int(hwnd)))
            return True

        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        if not candidates:
            return bool(cid)
        candidates.sort(key=lambda item: item[0], reverse=True)
        hwnd = candidates[0][1]

        SW_RESTORE = 9
        SW_SHOW = 5
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)

        fg_hwnd = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
        cur_tid = kernel32.GetCurrentThreadId()
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
        return True
    except Exception:
        LOGGER.debug("bring_antigravity_to_front failed", exc_info=True)
        return False


class _PendingSlot:
    def __init__(self, req: ApprovalRequest) -> None:
        self.req = req
        self.event = threading.Event()
        self.decision = "ask"
        self.reason = ""


class ApprovalBridgeServer(QObject):
    """Background HTTP server that dispatches hook requests onto Qt's GUI thread."""

    approval_requested = Signal(object)  # ApprovalRequest
    approval_cleared = Signal(str)       # request_id
    handoff_requested = Signal(object)   # dict: {sub_title, target, conversation_id}
    bg_task_changed = Signal(str, bool)  # (conversation_id, active)
    turn_finished = Signal(str)          # message text
    activity_ping = Signal(bool)         # running hint
    restart_requested = Signal()         # self-restart trigger

    def __init__(self, *, host: str = APPROVAL_HOST, port: int = APPROVAL_PORT, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.host = host
        self.port = port
        self._lock = threading.Lock()
        self._pending: dict[str, _PendingSlot] = {}
        # Session-level allowlist: {(conversation_id, tool_name_lower)}
        self._session_allowed: set[tuple[str, str]] = set()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._listening: bool = False

    @property
    def is_listening(self) -> bool:
        return self._listening and self._server is not None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > 256_000:
                    return {}
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                try:
                    data = json.loads(raw)
                    return data if isinstance(data, dict) else {}
                except Exception:
                    return {}

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._send_json(200, {"ok": True})
                    return
                self._send_json(404, {"ok": False})

            def do_POST(self) -> None:  # noqa: N802
                data = self._read_json()
                if self.path == "/approval/request":
                    req_id = str(data.get("id") or uuid.uuid4().hex[:12])
                    tool_name = str(data.get("toolName") or "").strip()
                    cid = str(data.get("conversationId") or "").strip()
                    session_key = str(data.get("sessionKey") or tool_name).strip().lower()
                    timeout_sec = max(5.0, min(280.0, float(data.get("timeout") or 240.0)))

                    # Fast-path if user already granted "Allow in Chat" for this tool/server in this conversation
                    if cid and session_key:
                        with bridge._lock:
                            if (cid, session_key) in bridge._session_allowed:
                                self._send_json(200, {"decision": "allow", "reason": tr("bridge_session_allowed")})
                                return

                    req = ApprovalRequest(
                        request_id=req_id,
                        tool_name=tool_name,
                        title=str(data.get("title") or tr("bubble_default_title")),
                        target=str(data.get("target") or tool_name or tr("bubble_default_target")),
                        detail=str(data.get("detail") or ""),
                        conversation_id=cid,
                        session_key=session_key,
                    )
                    slot = _PendingSlot(req)
                    with bridge._lock:
                        bridge._pending[req_id] = slot
                    LOGGER.info(
                        "Approval request received: id=%s tool=%s cid=%s timeout=%.0fs",
                        req_id,
                        tool_name,
                        cid[:8] if cid else "-",
                        timeout_sec,
                    )
                    bridge.approval_requested.emit(req)
                    answered = slot.event.wait(timeout=timeout_sec)
                    with bridge._lock:
                        bridge._pending.pop(req_id, None)
                    if not answered:
                        LOGGER.warning("Approval request timed out: id=%s tool=%s", req_id, tool_name)
                        bridge.approval_cleared.emit(req_id)
                        bridge.handoff_requested.emit(
                            {
                                "kind": "timeout",
                                "target": req.target,
                                "conversation_id": cid,
                            }
                        )
                        self._send_json(200, {"decision": "ask", "reason": tr("bridge_timeout_reason")})
                    else:
                        LOGGER.info("Approval request resolved: id=%s decision=%s", req_id, slot.decision)
                        self._send_json(200, {"decision": slot.decision, "reason": slot.reason})
                    return

                if self.path == "/event":
                    kind = str(data.get("kind") or "")
                    if kind == "tool_done":
                        req_id = str(data.get("id") or "")
                        if req_id:
                            bridge.resolve(req_id, "ask", "")
                    elif kind == "bg_task_active":
                        cid = str(data.get("conversationId") or "").strip()
                        if cid:
                            bridge.bg_task_changed.emit(cid, True)
                    elif kind == "turn_stop":
                        cid = str(data.get("conversationId") or "").strip()
                        if cid:
                            bridge.bg_task_changed.emit(cid, False)
                        bridge.activity_ping.emit(False)
                        reason = str(data.get("terminationReason") or "")
                        if reason not in {"USER_CANCELED"}:
                            bridge.turn_finished.emit(f"DONE:{cid}" if cid else tr("bridge_turn_done"))
                    elif kind == "turn_start":
                        bridge.activity_ping.emit(True)
                    elif kind == "notice":
                        msg = str(data.get("message") or "").strip()
                        if msg:
                            bridge.turn_finished.emit(msg)
                    elif kind == "handoff":
                        bridge.handoff_requested.emit(
                            {
                                "id": str(data.get("id") or ""),
                                "kind": str(data.get("subKind") or "ask_question"),
                                "sub_title": str(data.get("subTitle") or ""),
                                "target": str(data.get("target") or ""),
                                "conversation_id": str(data.get("conversationId") or ""),
                            }
                        )
                    elif kind == "restart":
                        bridge.restart_requested.emit()
                    self._send_json(200, {"ok": True})
                    return

                if self.path == "/restart":
                    bridge.restart_requested.emit()
                    self._send_json(200, {"ok": True})
                    return

                self._send_json(404, {"ok": False})

        def _write_status(listening: bool, err: str = "") -> None:
            if os.environ.get("AGY_CAPSULE_HOOK_DEBUG", "").strip() not in {"1", "true", "yes"}:
                return
            try:
                status_file = Path(__file__).resolve().parent.parent / "bridge_status.json"
                status_file.write_text(
                    json.dumps(
                        {
                            "listening": listening,
                            "host": self.host,
                            "port": self.port,
                            "pid": os.getpid(),
                            "ts": round(time.time(), 2),
                            "error": err,
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            except Exception:
                pass

        def _serve_loop() -> None:
            while not self._stop_event.is_set():
                try:
                    ThreadingHTTPServer.allow_reuse_address = True
                    server = ThreadingHTTPServer((self.host, self.port), Handler)
                    self._server = server
                    self._listening = True
                    LOGGER.info("ApprovalBridgeServer listening on %s:%s", self.host, self.port)
                    _write_status(True)
                    server.serve_forever(poll_interval=0.25)
                    break
                except OSError as exc:
                    self._listening = False
                    self._server = None
                    _write_status(False, str(exc))
                    LOGGER.warning("ApprovalBridgeServer bind %s:%s failed (%s); retrying in 1.5s", self.host, self.port, exc)
                    self._stop_event.wait(1.5)
            self._listening = False

        self._thread = threading.Thread(target=_serve_loop, name="agy-approval-bridge", daemon=True)
        self._thread.start()

    def resolve(self, request_id: str, decision: str, reason: str = "") -> None:
        with self._lock:
            slot = self._pending.get(request_id)
            if slot is not None and decision == "allow_session":
                skey = (slot.req.session_key or slot.req.tool_name).strip().lower()
                if slot.req.conversation_id and skey:
                    self._session_allowed.add((slot.req.conversation_id, skey))
                decision = "allow"
        if slot is not None:
            slot.decision = decision
            slot.reason = reason
            slot.event.set()
        self.approval_cleared.emit(request_id)

    def clear_session_allowlist(self) -> None:
        with self._lock:
            self._session_allowed.clear()

    def stop(self) -> None:
        self._stop_event.set()
        self._listening = False
        with self._lock:
            for slot in list(self._pending.values()):
                slot.decision = "ask"
                slot.event.set()
            self._pending.clear()
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
