# -*- coding: utf-8 -*-
"""Floating host window for AGY Capsule · 灵动胶囊 (pure minimal capsule, zero pet bloat)."""

from __future__ import annotations

import ctypes
import json
import logging
import re
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QMouseEvent
from PySide6.QtWidgets import QApplication, QMenu, QVBoxLayout, QWidget

from .approval_bridge import (
    ApprovalRequest,
    _hwnd_process_info,
    bring_antigravity_to_front,
    is_antigravity_in_foreground,
    raise_window_topmost_no_activate,
)
from .i18n import get_language_pref, set_language, tr
from .minimal_capsule import ApprovalBubbleWindow, MinimalCapsuleWidget
from .telemetry import LiveSnapshot, format_reset_countdown, format_tokens

LOGGER = logging.getLogger(__name__)

SOURCE_KEYS = {
    "ls": "src_ls",
    "pet_live": "src_pet_live",
    "hud_live": "src_hud_live",
    "transcript": "src_transcript",
}


class HudBar(QWidget):
    """Top-level frameless always-on-top capsule host."""

    settings_changed = Signal()
    language_changed = Signal(str)

    def __init__(
        self,
        *,
        settings: dict,
        on_open_meter: Callable[[], None],
        on_refresh: Callable[[], None],
        on_pin: Callable[[str], None],
        on_hide: Callable[[], None],
        on_approval_decision: Callable[[str, str, str], None] | None = None,
        on_restart: Callable[[], None] | None = None,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        set_language(settings.get("language"))
        self.setWindowTitle(tr("win_capsule_title"))

        self.settings = settings
        self._on_open_meter = on_open_meter
        self._on_refresh = on_refresh
        self._on_pin = on_pin
        self._on_hide = on_hide
        self._on_approval_decision = on_approval_decision
        self._on_restart = on_restart
        self._on_quit = on_quit

        self._drag_from: QPoint | None = None
        self._drag_moved: bool = False
        self._conversations: list[tuple[str, str]] = []
        self._active_conversation_id: str = ""
        self._last_snapshot: LiveSnapshot | None = None
        self._approval_queue: list[ApprovalRequest] = []
        self._active_approval_id: str = ""
        self._active_approval_ts: float = 0.0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.minimal_capsule = MinimalCapsuleWidget(scale=float(self.settings.get("capsule_scale") or 0.47))
        self.minimal_capsule.geometry_changed.connect(self._reposition_bubble_if_visible)
        outer.addWidget(self.minimal_capsule)

        self.approval_bubble = ApprovalBubbleWindow()
        self.approval_bubble.decision_made.connect(self._handle_approval_decision)
        self.approval_bubble.notice_closed.connect(self._on_notice_closed)

        # Single-click (220ms) toggles 5h reset <-> tok/s; double-click brings Antigravity to front
        self._single_click_timer = QTimer(self)
        self._single_click_timer.setSingleShot(True)
        self._single_click_timer.setInterval(220)
        self._single_click_timer.timeout.connect(self.minimal_capsule.toggle_top_right_mode)

        # Runs while an approval OR persistent handoff bubble is active: keeps bubble & capsule topmost
        self._approval_keepalive_timer = QTimer(self)
        self._approval_keepalive_timer.setInterval(500)
        self._approval_keepalive_timer.timeout.connect(self._keep_approval_visible)
        self._last_native_wait_count: int = 0
        self._active_handoff_cid: str = ""
        self._active_handoff_kind: str = ""
        self._active_handoff_req_id: str = ""
        self._handoff_seen_waiting: bool = False
        self._wait_clear_since: float = 0.0
        self._pending_handoff_payload: dict | None = None
        self._handoff_debounce_timer = QTimer(self)
        self._handoff_debounce_timer.setSingleShot(True)
        self._handoff_debounce_timer.setInterval(120)
        self._handoff_debounce_timer.timeout.connect(self._commit_pending_handoff)
        self._handoff_dismissed_until: dict[str, float] = {}
        self._last_bubble_resolved_ts: float = 0.0

        self.apply_appearance()

    def apply_appearance(self) -> None:
        set_language(self.settings.get("language"))
        self.setWindowTitle(tr("win_capsule_title"))
        self.approval_bubble.apply_language()
        self.minimal_capsule.set_scale(float(self.settings.get("capsule_scale") or 0.47))
        self.minimal_capsule.set_expand_mode(str(self.settings.get("capsule_expand_mode") or "hover"))
        self.minimal_capsule.set_quota_pool_override(str(self.settings.get("quota_pool_override") or "auto"))
        locked = bool(self.settings.get("hud_locked", False))
        self.setCursor(Qt.CursorShape.ArrowCursor if locked else Qt.CursorShape.SizeAllCursor)
        sz = self.minimal_capsule.sizeHint()
        self.minimal_capsule.setFixedSize(sz)
        self.setFixedSize(sz)
        self.minimal_capsule.update()
        self._reposition_bubble_if_visible()

    # ----- approval bubble & hook events --------------------------------------

    def _reposition_bubble_if_visible(self) -> None:
        if self.approval_bubble.isVisible():
            self.approval_bubble.reposition(self.geometry())

    def _keep_approval_visible(self) -> None:
        has_handoff = bool(self.approval_bubble._persistent_handoff and self.approval_bubble.isVisible())
        if not self._active_approval_id and not has_handoff:
            self._approval_keepalive_timer.stop()
            return
        # Self-heal if an old approval slot somehow outlived its 130s bridge timeout without clearing
        if (
            self._active_approval_id
            and self._active_approval_id != "demo-preview"
            and self._active_approval_ts > 0.0
            and (time.monotonic() - self._active_approval_ts) > 130.0
        ):
            LOGGER.warning("Auto-clearing stale approval slot id=%s", self._active_approval_id)
            stale_id = self._active_approval_id
            self._active_approval_id = ""
            self._active_approval_ts = 0.0
            self.approval_bubble.clear_approval(stale_id)
            self._show_next_approval()
            return
        if not self.isVisible():
            self.show()
        raise_window_topmost_no_activate(int(self.winId()), ensure_visible=True)
        if self._active_approval_id and not self.approval_bubble.isVisible() and self.approval_bubble._request is not None:
            self.approval_bubble.reposition(self.geometry())
            self.approval_bubble.show()
        if self.approval_bubble.isVisible():
            raise_window_topmost_no_activate(int(self.approval_bubble.winId()), ensure_visible=True)

    def _show_next_approval(self) -> None:
        if self._active_approval_id or not self._approval_queue:
            if not self._active_approval_id:
                self._approval_keepalive_timer.stop()
                self.minimal_capsule.set_waiting(False)
            return
        req = self._approval_queue.pop(0)
        self._active_approval_id = req.request_id
        self._active_approval_ts = time.monotonic()
        if not self.isVisible():
            self.restore_floating_position()
            self.show()
        self.raise_()
        ok_hud = raise_window_topmost_no_activate(int(self.winId()), ensure_visible=True)
        title_map = {cid: title for cid, title in self._conversations}
        if req.conversation_id:
            self.minimal_capsule.set_alert_target(req.conversation_id, title_map.get(req.conversation_id, ""))
        self.minimal_capsule.set_waiting(True)
        self.approval_bubble.show_approval(req, self.geometry())
        ok_bub = raise_window_topmost_no_activate(int(self.approval_bubble.winId()), ensure_visible=True)
        LOGGER.info(
            "Showing approval bubble: id=%s hud_vis=%s bub_vis=%s bub_geom=%s topmost=(%s,%s)",
            req.request_id,
            self.isVisible(),
            self.approval_bubble.isVisible(),
            (self.approval_bubble.x(), self.approval_bubble.y(), self.approval_bubble.width(), self.approval_bubble.height()),
            ok_hud,
            ok_bub,
        )
        if not self._approval_keepalive_timer.isActive():
            self._approval_keepalive_timer.start()

    def _handle_approval_decision(self, request_id: str, decision: str, reason: str) -> None:
        if request_id == self._active_approval_id:
            self._active_approval_id = ""
            self._active_approval_ts = 0.0
            if request_id != "demo-preview":
                self._last_bubble_resolved_ts = time.monotonic()
        if self._on_approval_decision is not None:
            self._on_approval_decision(request_id, decision, reason)
        self._show_next_approval()

    def show_approval_request(self, req: ApprovalRequest) -> None:
        # Never let a preview bubble block a real incoming approval request
        if self._active_approval_id == "demo-preview" and req.request_id != "demo-preview":
            self.approval_bubble.clear_approval("demo-preview")
            self._active_approval_id = ""
            self._active_approval_ts = 0.0
        if req.request_id == self._active_approval_id or any(q.request_id == req.request_id for q in self._approval_queue):
            return
        self._approval_queue.append(req)
        self._show_next_approval()

    def clear_approval_request(self, request_id: str) -> None:
        if not request_id:
            return
        if (
            self._pending_handoff_payload is not None
            and str(self._pending_handoff_payload.get("id") or "") == request_id
        ):
            self._handoff_debounce_timer.stop()
            self._pending_handoff_payload = None
        if request_id == self._active_handoff_req_id:
            self._active_handoff_req_id = ""
            self._active_handoff_cid = ""
            self._active_handoff_kind = ""
            self.approval_bubble.dismiss_handoff_if_active()
            self.minimal_capsule.set_completed(False)
        self._approval_queue = [q for q in self._approval_queue if q.request_id != request_id]
        if request_id == self._active_approval_id:
            self._active_approval_id = ""
            self._active_approval_ts = 0.0
            self.approval_bubble.clear_approval(request_id)
            self._show_next_approval()

    def set_bg_task_active(self, conversation_id: str, active: bool) -> None:
        self.minimal_capsule.set_bg_task_active(conversation_id, active)

    def show_turn_notice(self, message: str, *, force_highlight: bool = False) -> None:
        if not self.isVisible():
            return
        if message.startswith("DONE:"):
            cid = message[5:].strip()
            title_map = {c: t for c, t in self._conversations}
            chat_title = title_map.get(cid, "")
            if cid:
                self.minimal_capsule.set_alert_target(cid, chat_title)
            is_bg_chat = (
                is_antigravity_in_foreground()
                and bool(cid)
                and not self._is_target_chat_focused_in_foreground(cid, chat_title)
            )
            self.minimal_capsule.mark_turn_completed(force=force_highlight, bg_waiting=is_bg_chat)
            return
        if "压缩" in message or "/compact" in message or "compact" in message.lower():
            self.approval_bubble.show_notice(message, self.geometry())
            return
        self.minimal_capsule.mark_turn_completed(force=force_highlight)

    def show_handoff_alert(self, payload: dict) -> None:
        """Show a persistent fallback/handoff bubble so no question or native-gated prompt ever stalls unnoticed."""
        if not isinstance(payload, dict):
            return
        kind = str(payload.get("kind") or "ask_question")
        req_id = str(payload.get("id") or "").strip()
        # Debounce native_write / native_cmd by 120ms so tools already in Antigravity's "Always Allow" cache
        # finish & fire PostToolUse (`tool_done`) without even blinking a bubble!
        if kind in {"native_write", "native_cmd"} and req_id:
            self._pending_handoff_payload = dict(payload)
            self._handoff_debounce_timer.start()
            return
        self._present_handoff_alert(payload)

    def _commit_pending_handoff(self) -> None:
        payload = self._pending_handoff_payload
        self._pending_handoff_payload = None
        if isinstance(payload, dict):
            self._present_handoff_alert(payload)

    def _present_handoff_alert(self, payload: dict) -> None:
        kind = str(payload.get("kind") or "ask_question")
        req_id = str(payload.get("id") or "").strip()
        cid = str(payload.get("conversation_id") or "").strip()
        title_map = {c: t for c, t in self._conversations}
        chat_title = title_map.get(cid, "")
        target = str(payload.get("target") or "").strip() or chat_title or tr("handoff_ask_default")
        if kind == "timeout":
            sub_title = tr("handoff_timeout")
        elif kind == "native_wait":
            sub_title = tr("notice_bg_wait")
        elif kind == "native_write":
            sub_title = str(payload.get("sub_title") or "") or tr("handoff_native_write")
        elif kind == "native_cmd":
            sub_title = str(payload.get("sub_title") or "") or tr("handoff_native_cmd")
        else:
            sub_title = str(payload.get("sub_title") or "") or tr("handoff_ask_question")

        if not self.isVisible():
            self.restore_floating_position()
            self.show()
        if cid:
            self.minimal_capsule.set_alert_target(cid, chat_title)
        self._active_handoff_cid = cid
        self._active_handoff_kind = kind
        self._active_handoff_req_id = req_id
        self._handoff_seen_waiting = False
        # Flash & hold highlight until user clicks the bubble or focuses the target chat window
        self.minimal_capsule._handoff_hold = True
        self.minimal_capsule.mark_turn_completed(force=True, bg_waiting=True)
        self.approval_bubble.show_notice(
            target,
            self.geometry(),
            sub_title=sub_title,
            conversation_id=cid,
            title_hint=chat_title,
            persistent=True,
        )
        if not self._approval_keepalive_timer.isActive():
            self._approval_keepalive_timer.start()
        LOGGER.info("Showing handoff alert bubble: kind=%s cid=%s target=%s", kind, cid[:8], target[:40])

    def _on_notice_closed(self) -> None:
        if self._active_handoff_cid:
            # Give a 4.0s grace window after user clicks the handoff bubble to jump to Antigravity
            self._handoff_dismissed_until[self._active_handoff_cid] = time.monotonic() + 4.0
        self._active_handoff_cid = ""
        self._active_handoff_kind = ""
        self._active_handoff_req_id = ""
        if self.minimal_capsule._handoff_hold:
            self.minimal_capsule.set_completed(False)
        if not self._active_approval_id:
            self._approval_keepalive_timer.stop()

    def _is_target_chat_focused_in_foreground(self, target_cid: str, title_hint: str) -> bool:
        if not is_antigravity_in_foreground():
            return False
        if not target_cid and not title_hint:
            return True
        try:
            hwnd = int(ctypes.windll.user32.GetForegroundWindow() or 0)
            if hwnd:
                _, _, win_title = _hwnd_process_info(hwnd)
                head = re.sub(r"\s+", " ", (win_title or "").split(" - ", 1)[0].strip().rstrip(".…")).lower()
                hint_clean = re.sub(r"\s+", " ", (title_hint or "").strip().rstrip(".…")).lower()
                if len(head) >= 2 and len(hint_clean) >= 2:
                    n = min(len(head), len(hint_clean), 16)
                    return head[:n] == hint_clean[:n] or head.startswith(hint_clean) or hint_clean.startswith(head)
        except Exception:
            pass
        return False

    def set_activity_hint(self, running: bool) -> None:
        self.minimal_capsule.set_activity_hint(running)

    def hide_bubble(self) -> None:
        self.approval_bubble.hide()

    def _show_demo_approval(self) -> None:
        demo = ApprovalRequest(
            request_id="demo-preview",
            tool_name="run_command",
            title=tr("hook_allow_cmd"),
            target=tr("demo_target"),
            detail=tr("demo_detail"),
        )
        self.show_approval_request(demo)

    # ----- telemetry data -----------------------------------------------------

    def update_snapshot(self, snap: LiveSnapshot | None) -> None:
        self._last_snapshot = snap
        self.minimal_capsule.update_data(snap)
        if snap is None:
            self._last_native_wait_count = 0
            self.minimal_capsule.set_detail_tooltip(tr("tip_waiting"))
            return
        # State-driven persistent fallback bubble: catches EVERY native waiting prompt the user isn't actively viewing
        # (including away-in-Chrome, background parallel tab, post-bubble engine confirmation, or 2nd queued tool!)
        waiting_ids = set(snap.waiting_conversation_ids)
        if snap.waiting_for_user and snap.conversation_id:
            waiting_ids.add(snap.conversation_id)
        for stale_cid in [c for c in self._handoff_dismissed_until if c not in waiting_ids]:
            self._handoff_dismissed_until.pop(stale_cid, None)

        title_map = {cid: title for cid, title in (snap.conversations or [])}
        unseen_waiting_ids = [
            cid
            for cid in waiting_ids
            if not self._is_target_chat_focused_in_foreground(
                cid, title_map.get(cid, snap.title if cid == snap.conversation_id else "")
            )
        ]
        now_mono = time.monotonic()
        ready_for_native_fallback = (now_mono - self._last_bubble_resolved_ts) >= 0.8
        actionable_unseen = [
            cid for cid in unseen_waiting_ids if now_mono >= self._handoff_dismissed_until.get(cid, 0.0)
        ]
        if not self._active_approval_id:
            if actionable_unseen and ready_for_native_fallback:
                target_cid = actionable_unseen[0]
                chat_title = title_map.get(target_cid, snap.title if target_cid == snap.conversation_id else "")
                if len(actionable_unseen) > 1:
                    sub_msg = tr("notice_multi_wait", count=len(actionable_unseen))
                elif is_antigravity_in_foreground():
                    sub_msg = tr("notice_bg_wait")
                else:
                    sub_msg = tr("notice_native_wait")
                need_show = (
                    not self.approval_bubble._persistent_handoff
                    or not self.approval_bubble.isVisible()
                    or (self._active_handoff_kind == "native_wait" and self._active_handoff_cid != target_cid)
                )
                if need_show:
                    if not self.isVisible():
                        self.restore_floating_position()
                        self.show()
                    self._active_handoff_cid = target_cid
                    self._active_handoff_kind = "native_wait"
                    self._wait_clear_since = 0.0
                    self.minimal_capsule.set_alert_target(target_cid, chat_title)
                    self.minimal_capsule._handoff_hold = True
                    self.minimal_capsule.mark_turn_completed(force=True, bg_waiting=True)
                    self.approval_bubble.show_notice(
                        chat_title or sub_msg,
                        self.geometry(),
                        sub_title=sub_msg if chat_title else "",
                        conversation_id=target_cid,
                        title_hint=chat_title,
                        persistent=True,
                    )
                    if not self._approval_keepalive_timer.isActive():
                        self._approval_keepalive_timer.start()
                    LOGGER.info(
                        "Showing native-wait fallback bubble: cid=%s unseen=%d title=%s",
                        target_cid[:8],
                        len(actionable_unseen),
                        chat_title[:32],
                    )
            elif self.approval_bubble._persistent_handoff:
                ncid = self.approval_bubble._notice_cid or self._active_handoff_cid
                nhint = self.approval_bubble._notice_title_hint or title_map.get(ncid, "")
                age = now_mono - self.approval_bubble._handoff_ts
                focused_now = self._is_target_chat_focused_in_foreground(ncid, nhint)
                if ncid and ncid in waiting_ids:
                    self._handoff_seen_waiting = True
                    self._wait_clear_since = 0.0
                else:
                    if self._wait_clear_since <= 0.0:
                        self._wait_clear_since = now_mono
                clear_dur = (now_mono - self._wait_clear_since) if self._wait_clear_since > 0.0 else 0.0
                resolved_now = (
                    (self._active_handoff_kind == "native_wait" and clear_dur >= 3.2 and age > 1.0)
                    or (
                        self._active_handoff_kind in {"native_write", "native_cmd"}
                        and self._handoff_seen_waiting
                        and clear_dur >= 3.2
                        and age > 1.0
                    )
                    or (
                        self._active_handoff_kind in {"native_write", "native_cmd"}
                        and not self._active_handoff_req_id
                        and clear_dur >= 3.2
                        and age > 4.0
                    )
                )
                if resolved_now or (focused_now and age > 1.0):
                    self._active_handoff_cid = ""
                    self._active_handoff_kind = ""
                    self._active_handoff_req_id = ""
                    self._handoff_seen_waiting = False
                    self._wait_clear_since = 0.0
                    self.approval_bubble.dismiss_handoff_if_active()
                    self.minimal_capsule.set_completed(False)
        self._last_native_wait_count = len(waiting_ids)
        if (
            self.minimal_capsule._completed
            and self.minimal_capsule._bg_waiting_alert
            and not self._active_approval_id
            and not self.approval_bubble._persistent_handoff
        ):
            acid = self.minimal_capsule._alert_conversation_id
            ahint = self.minimal_capsule._alert_title_hint or title_map.get(acid, "")
            if self._is_target_chat_focused_in_foreground(acid, ahint):
                self.minimal_capsule.set_completed(False)
        self._conversations = snap.conversations
        if snap.conversation_id:
            self._active_conversation_id = snap.conversation_id

        def fmt_rate(value: float | None) -> str:
            return f"{value:.1f} tok/s" if value else "—"

        rate = snap.display_rate if snap.running else 0.0
        rate_str = f"{rate:.1f} tok/s" if (snap.running and rate) else tr("tip_idle_rate")
        ttft = f"{snap.latest_ttft_ms / 1000:.2f}s" if snap.latest_ttft_ms else "—"
        pool_override = str(self.settings.get("quota_pool_override") or "auto")
        if pool_override in {"gemini", "other"}:
            active_group_label = (
                tr("tip_pool_gemini_locked") if pool_override == "gemini" else tr("tip_pool_other_locked")
            )
            other_group_key = "other" if pool_override == "gemini" else "gemini"
        else:
            active_group_label = snap.quota_group_label
            other_group_key = "gemini" if snap.quota_group_label != "Gemini" else "other"

        quota_lines = []
        for kind, caption in (("5h", tr("tip_quota_5h")), ("week", tr("tip_quota_week"))):
            if pool_override in {"gemini", "other"}:
                q, reset = snap.quota_for_group(pool_override, kind)
                if q is None:
                    q, reset = snap.quota_for(kind)
            else:
                q, reset = snap.quota_for(kind)
            if q is None:
                quota_lines.append(f"{caption} —")
            else:
                countdown = format_reset_countdown(reset)
                quota_lines.append(f"{caption} {q:.1f}%" + (f" ({countdown})" if countdown else ""))
        quota_detail = " | ".join(quota_lines)
        other_group_name = "Gemini" if other_group_key == "gemini" else "Claude/GPT"
        o5, _ = snap.quota_for_group(other_group_key, "5h")
        ow, _ = snap.quota_for_group(other_group_key, "week")
        other_quota_line = (
            tr("tip_other_pool", name=other_group_name, q5=o5, qw=ow)
            if (o5 is not None and ow is not None)
            else ""
        )
        pct = snap.context_pct
        mode = tr("tip_mode_pinned") if self.settings.get("pinned_conversation") else tr("tip_mode_auto")
        auto_str = (
            tr("tip_auto_on", k=int(self.settings.get("auto_compact_threshold_k") or 350))
            if self.settings.get("auto_compact_enabled", True)
            else tr("tip_auto_off")
        )
        src_key = SOURCE_KEYS.get(snap.source)
        src_label = tr(src_key) if src_key else snap.source
        tip_lines = [
            tr("tip_conv", title=snap.title, mode=mode),
            tr("tip_model", sel=snap.selected_model_label, last=snap.last_step_model_label),
            "────────────────────────────",
            tr("tip_speed", rate=rate_str, avg=fmt_rate(snap.avg_decode_tps), ttft=ttft),
            tr("tip_quota_cur", group=active_group_label, detail=quota_detail),
        ]
        if other_quota_line:
            tip_lines.append(other_quota_line)
        tip_lines.extend(
            (
                tr("tip_cache", pct=snap.cache_hit_pct),
                tr("tip_context", used=snap.context_used_tokens, limit=snap.context_limit_tokens, pct=pct),
                tr("tip_auto_compact", state=auto_str),
                tr("tip_total_tokens", total=format_tokens(snap.cumulative_total_tokens)),
                tr("tip_source", src=src_label),
                "────────────────────────────",
                tr("tip_footer"),
            )
        )
        self.minimal_capsule.set_detail_tooltip("\n".join(tip_lines))

    # ----- positioning & mouse ------------------------------------------------

    def restore_floating_position(self) -> None:
        x, y = self.settings.get("hud_x"), self.settings.get("hud_y")
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        if isinstance(x, int) and isinstance(y, int) and area.adjusted(-60, -10, 0, 0).contains(QPoint(x, y)):
            self.move(x, y)
        else:
            self.move(area.center().x() - self.width() // 2, area.bottom() - 78)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_moved = False
            if not self.settings.get("hud_locked", False):
                self._drag_from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_from is not None:
            new_pos = event.globalPosition().toPoint() - self._drag_from
            if (new_pos - self.pos()).manhattanLength() > 3:
                self._drag_moved = True
            if self._drag_moved:
                self.move(new_pos)
                self._reposition_bubble_if_visible()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        was_moved = self._drag_moved
        if self._drag_from is not None:
            self._drag_from = None
            if was_moved:
                self.settings["hud_x"], self.settings["hud_y"] = self.x(), self.y()
                self.settings_changed.emit()
                return
        if event.button() == Qt.MouseButton.LeftButton and not was_moved:
            if self.minimal_capsule.is_in_top_region(event.position().y()):
                self._single_click_timer.start()
            else:
                self._single_click_timer.stop()
                self._on_open_meter()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self._single_click_timer.stop()
        if self.minimal_capsule.is_in_top_region(event.position().y()):
            target_cid, target_title = self.minimal_capsule.consume_alert_target()
            if not target_cid and self.approval_bubble.isVisible() and self.approval_bubble._request is not None:
                target_cid = self.approval_bubble._request.conversation_id
            self.minimal_capsule.set_completed(False)
            bring_antigravity_to_front(conversation_id=target_cid, title_hint=target_title)
        else:
            self._on_open_meter()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)

        def toggle(text: str, checked: bool, callback: Callable[[], None]) -> QAction:
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(checked)
            action.triggered.connect(callback)
            return action

        menu.addAction(tr("menu_back_agy"), bring_antigravity_to_front)
        menu.addAction(tr("menu_open_meter"), self._on_open_meter)
        menu.addSeparator()

        cur_thr = int(self.settings.get("auto_compact_threshold_k") or 350)
        auto_on = bool(self.settings.get("auto_compact_enabled", True))
        menu.addAction(tr("menu_compact_now"), self._trigger_manual_compact)
        toggle(tr("menu_auto_compact", k=cur_thr), auto_on, self._toggle_auto_compact)
        thr_menu = menu.addMenu(tr("menu_compact_threshold"))
        thr_group = QActionGroup(thr_menu)
        for tk in (200, 250, 300, 350, 400, 450):
            act = thr_menu.addAction(f"{tk}K{tr('menu_default_suffix') if tk == 350 else ''}")
            act.setCheckable(True)
            act.setChecked(cur_thr == tk)
            thr_group.addAction(act)
            act.triggered.connect(lambda _c=False, v=tk: self._set_compact_threshold(v))
        menu.addSeparator()

        size_menu = menu.addMenu(tr("menu_size"))
        size_group = QActionGroup(size_menu)
        cur_scale = float(self.settings.get("capsule_scale") or 0.47)
        for sc_val, sc_key in (
            (0.40, "menu_size_040"),
            (0.47, "menu_size_047"),
            (0.56, "menu_size_056"),
            (0.68, "menu_size_068"),
            (0.85, "menu_size_085"),
        ):
            act = size_menu.addAction(tr(sc_key))
            act.setCheckable(True)
            act.setChecked(abs(cur_scale - sc_val) < 0.03)
            size_group.addAction(act)
            act.triggered.connect(lambda _c=False, v=sc_val: self._set_capsule_scale(v))

        exp_menu = menu.addMenu(tr("menu_expand"))
        exp_group = QActionGroup(exp_menu)
        cur_exp = str(self.settings.get("capsule_expand_mode") or "hover")
        for mode_key, label_key in (
            ("hover", "menu_expand_hover"),
            ("expanded", "menu_expand_expanded"),
            ("compact", "menu_expand_compact"),
        ):
            act = exp_menu.addAction(tr(label_key))
            act.setCheckable(True)
            act.setChecked(cur_exp == mode_key)
            exp_group.addAction(act)
            act.triggered.connect(lambda _c=False, v=mode_key: self._set_expand_mode(v))

        toggle(tr("menu_lock_pos"), bool(self.settings.get("hud_locked")), self._toggle_lock)
        toggle(
            tr("menu_auto_allow_fg_sandbox"),
            bool(self.settings.get("auto_allow_fg_sandbox", True)),
            self._toggle_auto_allow_fg_sandbox,
        )
        menu.addSeparator()

        pool_menu = menu.addMenu(tr("menu_pool"))
        pool_group = QActionGroup(pool_menu)
        cur_pool = str(self.settings.get("quota_pool_override") or "auto")
        for pool_key, label_key in (
            ("auto", "menu_pool_auto"),
            ("gemini", "menu_pool_gemini"),
            ("other", "menu_pool_other"),
        ):
            act = pool_menu.addAction(tr(label_key))
            act.setCheckable(True)
            act.setChecked(cur_pool == pool_key)
            pool_group.addAction(act)
            act.triggered.connect(lambda _c=False, v=pool_key: self._set_quota_pool(v))

        pinned = self.settings.get("pinned_conversation", "")
        toggle(tr("menu_auto_follow"), not pinned, lambda: self._on_pin(""))
        if self._conversations:
            sub = menu.addMenu(tr("menu_pin_conv"))
            for cid, title in self._conversations:
                act = sub.addAction(title or cid[:8])
                act.setCheckable(True)
                act.setChecked(cid == pinned)
                act.triggered.connect(lambda _c=False, value=cid: self._on_pin(value))

        lang_menu = menu.addMenu(tr("menu_language"))
        lang_group = QActionGroup(lang_menu)
        cur_lang = str(self.settings.get("language") or get_language_pref() or "auto")
        for lang_key, label_key in (
            ("auto", "menu_lang_auto"),
            ("zh", "menu_lang_zh"),
            ("en", "menu_lang_en"),
        ):
            act = lang_menu.addAction(tr(label_key))
            act.setCheckable(True)
            act.setChecked(cur_lang == lang_key)
            lang_group.addAction(act)
            act.triggered.connect(lambda _c=False, v=lang_key: self._set_language(v))
        menu.addSeparator()

        menu.addAction(tr("menu_preview_approval"), self._show_demo_approval)
        menu.addAction(tr("menu_preview_highlight"), lambda: self.show_turn_notice(tr("bridge_turn_done"), force_highlight=True))
        menu.addAction(tr("menu_refresh"), self._on_refresh)
        menu.addSeparator()
        menu.addAction(tr("menu_hide"), self._on_hide)
        if self._on_restart is not None:
            menu.addAction(tr("menu_restart"), self._on_restart)
        if self._on_quit is not None:
            menu.addAction(tr("menu_quit"), self._on_quit)
        menu.exec(event.globalPos())

    def _trigger_manual_compact(self) -> None:
        cid = str(self.settings.get("pinned_conversation") or self._active_conversation_id or "").strip()
        try:
            out_dir = Path.home() / ".gemini" / "antigravity" / "sidecar_data" / "agy-capsule"
            out_dir.mkdir(parents=True, exist_ok=True)
            req_path = out_dir / "compact_request.json"
            payload = {"conversationId": cid, "requestedMs": int(time.time() * 1000)}
            req_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            self.show_turn_notice(tr("notice_compact_sent"))
        except Exception:
            self.show_turn_notice(tr("notice_compact_failed"))

    def _toggle_auto_compact(self) -> None:
        self.settings["auto_compact_enabled"] = not bool(self.settings.get("auto_compact_enabled", True))
        self.settings_changed.emit()

    def _set_compact_threshold(self, threshold_k: int) -> None:
        self.settings["auto_compact_threshold_k"] = int(threshold_k)
        self.settings["auto_compact_enabled"] = True
        self.settings_changed.emit()

    def _set_capsule_scale(self, scale: float) -> None:
        self.settings["capsule_scale"] = float(scale)
        self.minimal_capsule.set_scale(float(scale))
        self.settings_changed.emit()

    def _set_expand_mode(self, mode: str) -> None:
        self.settings["capsule_expand_mode"] = mode
        self.minimal_capsule.set_expand_mode(mode)
        self.settings_changed.emit()

    def _set_quota_pool(self, pool: str) -> None:
        self.settings["quota_pool_override"] = pool
        self.minimal_capsule.set_quota_pool_override(pool)
        if self._last_snapshot is not None:
            self.update_snapshot(self._last_snapshot)
        self.settings_changed.emit()

    def _set_language(self, lang_pref: str) -> None:
        self.settings["language"] = lang_pref
        resolved = set_language(lang_pref)
        self.apply_appearance()
        if self._last_snapshot is not None:
            self.update_snapshot(self._last_snapshot)
        else:
            self.minimal_capsule.set_detail_tooltip(tr("tip_waiting"))
        self.language_changed.emit(resolved)
        self.settings_changed.emit()

    def _toggle_lock(self) -> None:
        self.settings["hud_locked"] = not bool(self.settings.get("hud_locked"))
        self.apply_appearance()
        self.settings_changed.emit()

    def _toggle_auto_allow_fg_sandbox(self) -> None:
        self.settings["auto_allow_fg_sandbox"] = not bool(self.settings.get("auto_allow_fg_sandbox", True))
        self.settings_changed.emit()
