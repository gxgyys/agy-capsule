# -*- coding: utf-8 -*-
"""Pixel-accurate minimal matte-black glowing capsule & approval bubble.

Built directly from the user's Illustrator artwork & typography specification:
- Top primary metrics:
    5h quota %   -> Bahnschrift Light Condensed (18.064pt ratio)
    speed t/s    -> Bahnschrift SemiCondensed   (11.484pt ratio)
- Expanded drawer metrics (only shown on hover or explicit lock):
    week % / ctx -> HarmonyOS Sans SC Medium    (8.0pt ratio)
- Interior breathing glow:
    Uses the user's exact 920x214 RGBA PNG artwork (glow_green / glow_yellow /
    glow_red) composited with an ultra-slow 8.4s sine-wave opacity breath while
    running, and pure matte black (0.0 opacity) while idle.
- Top-anchored expansion:
    The top capsule stays pinned at its exact screen Y coordinate; hovering
    smoothly slides the lower drawer out downward while moving the weekly-quota
    white progress line along the bottom edge.
- Native-aligned approval bubble:
    Detached floating window anchored above the capsule with 4 pills:
    允许本次 / 本对话允许 / 拒绝 / ··· (expands full detail + inline redirect input).
"""

from __future__ import annotations

import math
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .approval_bridge import (
    ApprovalRequest,
    bring_antigravity_to_front,
    is_antigravity_in_foreground,
    raise_window_topmost_no_activate,
)
from .i18n import tr
from .telemetry import LiveSnapshot, format_tokens, parse_iso_ms

COLOR_LIME = QColor("#C6F836")
COLOR_YELLOW = QColor("#EBD43E")
COLOR_RED = QColor("#FF453A")
COLOR_OFFLINE = QColor("#6B7280")
COLOR_IDLE_BOLT = QColor("#525866")
COLOR_IDLE_TEXT = QColor("#9CA3AF")


def _lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    f = max(0.0, min(1.0, float(t)))
    return QColor(
        int(round(c1.red() + (c2.red() - c1.red()) * f)),
        int(round(c1.green() + (c2.green() - c1.green()) * f)),
        int(round(c1.blue() + (c2.blue() - c1.blue()) * f)),
        int(round(c1.alpha() + (c2.alpha() - c1.alpha()) * f)),
    )


def _asset_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "minimal_capsule"


_BUNDLED_FONTS_LOADED = False


def _ensure_bundled_fonts() -> None:
    """Load bundled open-source / free-commercial fonts from assets/fonts so any PC renders 1:1."""
    global _BUNDLED_FONTS_LOADED
    if _BUNDLED_FONTS_LOADED:
        return
    _BUNDLED_FONTS_LOADED = True
    font_dir = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    if not font_dir.is_dir():
        return
    for ext in ("*.otf", "*.ttf"):
        for fp in sorted(font_dir.glob(ext)):
            try:
                QFontDatabase.addApplicationFont(str(fp))
            except Exception:
                pass


def _load_font_px(
    family: str,
    style: str,
    target_cap_px: float,
    sample: str = "90",
    fallback_family: str = "Segoe UI",
    letter_spacing_pct: float = 100.0,
) -> QFont:
    """Load font locked to an exact rendered pixel cap-height (DPI-independent, 1:1 with vector mockup)."""
    _ensure_bundled_fonts()
    est_px = max(7, int(round(target_cap_px / 0.71)))
    f = QFontDatabase.font(family, style, est_px)
    if family.lower() not in f.family().lower():
        # Try family+style combined name (Windows Qt often registers e.g. 'D-DIN-PRO Medium')
        alt = QFontDatabase.font(f"{family} {style}".strip(), "", est_px)
        if family.lower() in alt.family().lower():
            f = alt
        else:
            f = QFont(fallback_family)
    f.setPixelSize(est_px)
    low_style = style.lower()
    if "semibold" in low_style or "demibold" in low_style:
        f.setWeight(QFont.Weight.DemiBold)
    elif "medium" in low_style:
        f.setWeight(QFont.Weight.Medium)
    elif "bold" in low_style:
        f.setWeight(QFont.Weight.Bold)
    if abs(letter_spacing_pct - 100.0) > 0.1:
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, letter_spacing_pct)
    try:
        measured = QFontMetricsF(f).tightBoundingRect(sample).height()
        if measured > 2.0:
            corrected = max(7, int(round(est_px * (target_cap_px / measured))))
            if corrected != est_px:
                f.setPixelSize(corrected)
    except Exception:
        pass
    return f


def _accent_for_5h(pct: float | None, offline: bool = False) -> tuple[QColor, str]:
    if offline:
        return COLOR_OFFLINE, "green"
    if pct is None:
        return COLOR_LIME, "green"
    if pct <= 15.0:
        return COLOR_RED, "red"
    if pct <= 50.0:
        return COLOR_YELLOW, "yellow"
    return COLOR_LIME, "green"


def _accent_for_week(pct: float | None) -> QColor:
    if pct is None:
        return COLOR_LIME
    if pct <= 15.0:
        return COLOR_RED
    if pct <= 50.0:
        return COLOR_YELLOW
    return COLOR_LIME


def _accent_for_context(pct: float) -> QColor:
    if pct >= 80.0:
        return COLOR_RED
    if pct >= 55.0:
        return COLOR_YELLOW
    return COLOR_LIME


def _draw_lightning(painter: QPainter, cx: float, cy: float, h: float, color: QColor) -> None:
    """Draw a stout, slightly rounded-corner lightning bolt matching the high-res mockup."""
    w = h * 0.78
    pts = [
        QPointF(cx + w * 0.18, cy - h * 0.46),
        QPointF(cx - w * 0.46, cy + h * 0.05),
        QPointF(cx - w * 0.06, cy + h * 0.05),
        QPointF(cx - w * 0.20, cy + h * 0.46),
        QPointF(cx + w * 0.46, cy - h * 0.05),
        QPointF(cx + w * 0.06, cy - h * 0.05),
    ]
    painter.save()
    # Slight same-color RoundJoin pen reproduces the soft rounded corners in the vector mockup
    painter.setPen(QPen(color, max(1.0, h * 0.085), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(color)
    painter.drawPolygon(QPolygonF(pts))
    painter.restore()


def _draw_calendar_icon(painter: QPainter, x: float, y: float, size: float, color: QColor) -> None:
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    # Rounded calendar body matching the user's artwork
    body = QRectF(x, y + size * 0.18, size, size * 0.78)
    painter.drawRoundedRect(body, size * 0.24, size * 0.24)
    # Top tabs
    tab_w = size * 0.18
    tab_h = size * 0.26
    painter.drawRoundedRect(QRectF(x + size * 0.20, y, tab_w, tab_h), tab_w * 0.45, tab_w * 0.45)
    painter.drawRoundedRect(QRectF(x + size * 0.62, y, tab_w, tab_h), tab_w * 0.45, tab_w * 0.45)
    # Dark inner header bar
    painter.setBrush(QColor("#020203"))
    painter.drawRoundedRect(QRectF(x + size * 0.15, y + size * 0.42, size * 0.70, size * 0.11), 0.6, 0.6)
    painter.restore()


def _draw_arrows_icon(painter: QPainter, x: float, y: float, size: float, color: QColor) -> None:
    painter.save()
    pen = QPen(color, max(1.6, size * 0.145), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    lx = x + size * 0.30
    rx = x + size * 0.70
    ty = y + size * 0.14
    by = y + size * 0.86
    painter.drawLine(QPointF(lx, by), QPointF(lx, ty))
    painter.drawLine(QPointF(lx - size * 0.20, ty + size * 0.23), QPointF(lx, ty))
    painter.drawLine(QPointF(rx, ty), QPointF(rx, by))
    painter.drawLine(QPointF(rx + size * 0.20, by - size * 0.23), QPointF(rx, by))
    painter.restore()


def _build_top_progress_arc(rect: QRectF, radius: float, fraction: float) -> QPainterPath:
    """Build the upper semicircle+top-edge progress path draining from left to right.

    Full (fraction=1.0): left waist (180°) -> top-left arc -> top edge -> top-right arc -> right waist (0°).
    Partial (e.g. 0.9): starts partway along the path from the left and finishes at the right waist.
    """
    frac = max(0.0, min(1.0, fraction))
    path = QPainterPath()
    if frac <= 0.001:
        return path

    x, y, w = rect.x(), rect.y(), rect.width()
    r = min(radius, w / 2.0)
    straight = max(0.0, w - 2.0 * r)
    arc_len = 0.5 * math.pi * r
    total = arc_len + straight + arc_len
    if total <= 0.0:
        return path

    start_d = total * (1.0 - frac)
    tl_box = QRectF(x, y, 2.0 * r, 2.0 * r)
    tr_box = QRectF(x + w - 2.0 * r, y, 2.0 * r, 2.0 * r)

    started = False

    # Segment 1: top-left quarter arc (angle 180° -> 90°, clockwise sweep -90°)
    if start_d < arc_len:
        seg_frac = start_d / arc_len  # 0 at 180°, 1 at 90°
        start_deg = 180.0 - 90.0 * seg_frac
        sweep_deg = -(90.0 * (1.0 - seg_frac))
        rad = math.radians(start_deg)
        sx = (x + r) + r * math.cos(rad)
        sy = (y + r) - r * math.sin(rad)
        path.moveTo(sx, sy)
        path.arcTo(tl_box, start_deg, sweep_deg)
        started = True

    # Segment 2: top horizontal straight edge
    if start_d < arc_len + straight:
        local_start = max(0.0, start_d - arc_len)
        sx = x + r + local_start
        ex = x + w - r
        if not started:
            path.moveTo(sx, y)
            started = True
        path.lineTo(ex, y)

    # Segment 3: top-right quarter arc (angle 90° -> 0°, clockwise sweep -90°)
    local_arc_start = max(0.0, start_d - (arc_len + straight))
    if local_arc_start < arc_len:
        seg_frac = local_arc_start / arc_len  # 0 at 90°, 1 at 0°
        start_deg = 90.0 - 90.0 * seg_frac
        sweep_deg = -(90.0 * (1.0 - seg_frac))
        if not started:
            rad = math.radians(start_deg)
            sx = (x + w - r) + r * math.cos(rad)
            sy = (y + r) - r * math.sin(rad)
            path.moveTo(sx, sy)
        path.arcTo(tr_box, start_deg, sweep_deg)

    return path


def _build_drawer_outer_path(rect: QRectF, top_r: float, bottom_r: float) -> QPainterPath:
    """Rounded shell whose top is a true semicircle pill and bottom extends straight down to crisp corners."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    tr = min(top_r, h / 2.0, w / 2.0)
    br = min(bottom_r, h / 2.0, w / 2.0)
    path = QPainterPath()
    path.moveTo(x + tr, y)
    path.lineTo(x + w - tr, y)
    path.arcTo(QRectF(x + w - 2 * tr, y, 2 * tr, 2 * tr), 90, -90)
    path.lineTo(x + w, y + h - br)
    path.arcTo(QRectF(x + w - 2 * br, y + h - 2 * br, 2 * br, 2 * br), 0, -90)
    path.lineTo(x + br, y + h)
    path.arcTo(QRectF(x, y + h - 2 * br, 2 * br, 2 * br), 270, -90)
    path.lineTo(x, y + tr)
    path.arcTo(QRectF(x, y, 2 * tr, 2 * tr), 180, -90)
    path.closeSubpath()
    return path


class MinimalCapsuleWidget(QWidget):
    """Top-anchored matte-black capsule using the user's original PNG glow layers."""

    geometry_changed = Signal()

    # 1:1 pixel-measured ratios from the user's updated Illustrator artwork (362x98 compact, 362x146 expanded)
    BASE_W = 244.0
    BASE_COMPACT_H = 65.6   # 244 / 65.6 = 3.720 (compact pill)
    BASE_EXPANDED_H = 98.4  # 244 / 98.4 = 2.480 (exact match to 362 / 146 updated expanded drawer)
    BASE_RING_GAP = 4.2     # Concentric black ring between outer 5h rim and inner glow capsule

    BREATH_PERIOD_SEC = 8.4  # Ultra-slow 8.4s cycle so movies/focus aren't disturbed

    def __init__(self, parent: QWidget | None = None, *, scale: float = 0.47) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)

        self._scale: float = max(0.36, min(1.30, float(scale)))
        self._glow_pixmaps: dict[str, QPixmap] = {}
        self._load_glow_assets()
        self._rebuild_fonts()

        self._quota_5h: float | None = None
        self._quota_5h_reset: str | None = None
        self._quota_week: float | None = None
        self._quota_week_reset: str | None = None
        self._speed_tps: float | None = None
        self._ctx_tokens: int = 0
        self._ctx_pct: float = 0.0
        self._running: bool = False
        self._waiting: bool = False
        self._completed: bool = False
        self._offline: bool = False
        self._hovered: bool = False
        self._expand_mode: str = "hover"  # "hover" | "expanded" | "compact"
        self._top_right_mode: str = "reset"  # "reset" (default 4:30) | "speed" (⚡ 94.5 t/s)
        self._quota_pool_override: str = "auto"  # "auto" | "gemini" | "other"
        self._detail_tooltip: str = ""

        # Animation & multi-task state
        self._glow_level: float = 0.0
        self._highlight_level: float = 0.0  # 0.0 = dark matte, 1.0 = solid accent highlight
        self._flash_start: float = 0.0      # >0 during the 0.62s "flash once then stay solid" intro
        self._wait_for_unfocus_first: bool = False
        self._bg_waiting_alert: bool = False
        self._handoff_hold: bool = False
        self._alert_conversation_id: str = ""
        self._alert_title_hint: str = ""
        self._prev_running_ids: set[str] = set()
        self._prev_bg_waiting_ids: set[str] = set()
        self._prev_bg_unread_ids: set[str] = set()
        self._unread_initialized: bool = False
        self._breath_start: float = time.monotonic()
        self._expand_progress: float = 0.0  # 0.0 = compact, 1.0 = expanded

        self._leave_timer = QTimer(self)
        self._leave_timer.setSingleShot(True)
        self._leave_timer.setInterval(1500)
        self._leave_timer.timeout.connect(self._on_leave_settled)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)  # ~30fps
        self._anim_timer.timeout.connect(self._tick)

        # Runs ONLY while completion highlight is active: auto-dismisses when user focuses Antigravity
        self._fg_watch_timer = QTimer(self)
        self._fg_watch_timer.setInterval(400)
        self._fg_watch_timer.timeout.connect(self._check_foreground_dismiss)

        self.setFixedSize(self._scaled_w(), self._scaled_compact_h())

    def _scaled_w(self) -> int:
        return int(round(self.BASE_W * self._scale))

    def _scaled_compact_h(self) -> int:
        return int(round(self.BASE_COMPACT_H * self._scale))

    def _scaled_expanded_h(self) -> int:
        return int(round(self.BASE_EXPANDED_H * self._scale))

    def _rebuild_fonts(self) -> None:
        s = self._scale
        # Bundled SIL OFL D-DIN-PRO (Medium 18.064 / SemiBold 11.484) + HarmonyOS Sans Medium
        self._font_big = _load_font_px("D-DIN-PRO", "Medium", 32.5 * s, "100%", letter_spacing_pct=97.0)
        self._font_reset = _load_font_px("D-DIN-PRO", "SemiBold", 21.1 * s, "4:30", letter_spacing_pct=98.5)
        self._font_speed_num = _load_font_px("D-DIN-PRO", "SemiBold", 21.1 * s, "94.5", letter_spacing_pct=98.5)
        self._font_speed_unit = _load_font_px("D-DIN-PRO", "SemiBold", 18.6 * s, "t/s", letter_spacing_pct=98.0)
        self._font_sub = _load_font_px("HarmonyOS Sans", "Medium", 19.0 * s, "90%", fallback_family="Microsoft YaHei UI")

    def toggle_top_right_mode(self) -> str:
        self._top_right_mode = "speed" if self._top_right_mode == "reset" else "reset"
        self.update()
        return self._top_right_mode

    def set_detail_tooltip(self, text: str) -> None:
        self._detail_tooltip = text or ""

    def is_in_top_region(self, local_y: float) -> bool:
        return local_y <= self._scaled_compact_h()

    def _format_5h_reset_hm(self) -> str:
        if self._offline:
            return "—:—"
        target_ms = parse_iso_ms(self._quota_5h_reset)
        if target_ms is None:
            if self._quota_5h is not None and self._quota_5h >= 99.5:
                return "5:00"
            return "—:—"
        rem_ms = target_ms - int(time.time() * 1000)
        if rem_ms <= 0:
            return "0:00"
        total_min = max(1, (rem_ms + 30_000) // 60_000)
        hours = total_min // 60
        mins = total_min % 60
        return f"{hours}:{mins:02d}"

    def _format_week_reset(self) -> str:
        if self._offline:
            return "—"
        target_ms = parse_iso_ms(self._quota_week_reset)
        if target_ms is None:
            if self._quota_week is not None and self._quota_week >= 99.5:
                return "7D.0h"
            return "—"
        rem_ms = target_ms - int(time.time() * 1000)
        if rem_ms <= 0:
            return "0D.0h"
        total_min = max(1, (rem_ms + 30_000) // 60_000)
        total_hours = total_min // 60
        days = total_hours // 24
        hours = total_hours % 24
        mins = total_min % 60
        if days >= 1:
            return f"{days}D.{hours}h"
        if hours >= 1:
            return f"{hours}h.{mins:02d}m"
        return f"{max(1, mins)}m"

    def set_scale(self, scale: float) -> None:
        clamped = max(0.36, min(1.30, float(scale)))
        if abs(clamped - self._scale) < 0.005:
            return
        self._scale = clamped
        self._rebuild_fonts()
        sz = self.sizeHint()
        self.setFixedSize(sz)
        if self.parentWidget() is not None:
            self.parentWidget().setFixedSize(sz)
        self.geometry_changed.emit()
        self.update()

    def _load_glow_assets(self) -> None:
        ad = _asset_dir()
        for key in ("green", "yellow", "red"):
            p = ad / f"glow_{key}.png"
            if p.is_file():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    self._glow_pixmaps[key] = pm

    def _want_expanded(self) -> bool:
        if self._expand_mode == "expanded":
            return True
        if self._expand_mode == "compact":
            return False
        # Strictly compact by default; expand ONLY when cursor hovers over the capsule
        return self._hovered

    def set_expand_mode(self, mode: str) -> None:
        if mode not in {"hover", "expanded", "compact"}:
            mode = "hover"
        self._expand_mode = mode
        self._ensure_timer()

    def set_quota_pool_override(self, pool: str) -> None:
        if pool not in {"auto", "gemini", "other"}:
            pool = "auto"
        self._quota_pool_override = pool
        self.update()

    def _lift_host_topmost(self) -> None:
        win = self.window()
        if win is not None and win.isVisible():
            raise_window_topmost_no_activate(int(win.winId()))

    def set_waiting(self, waiting: bool) -> None:
        was = self._waiting
        self._waiting = bool(waiting)
        if self._waiting:
            self._completed = False
            self._fg_watch_timer.stop()
            if not was:
                self._breath_start = time.monotonic()
            self._lift_host_topmost()
        self._ensure_timer()
        self.update()

    FLASH_DURATION_SEC = 0.62

    def _trigger_flash(self) -> None:
        """Start a crisp single flash pulse before holding steady solid highlight."""
        self._flash_start = time.monotonic()
        self._lift_host_topmost()
        self._ensure_timer()
        self.update()

    def set_alert_target(self, conversation_id: str, title_hint: str = "") -> None:
        if conversation_id:
            self._alert_conversation_id = conversation_id
        if title_hint:
            self._alert_title_hint = title_hint

    def consume_alert_target(self) -> tuple[str, str]:
        target = (self._alert_conversation_id, self._alert_title_hint)
        self._alert_conversation_id = ""
        self._alert_title_hint = ""
        return target

    def set_completed(self, completed: bool, *, bg_waiting: bool = False) -> None:
        was_completed = self._completed
        self._completed = bool(completed)
        if not completed:
            self._handoff_hold = False
        if self._completed:
            self._bg_waiting_alert = bool(bg_waiting)
            self._lift_host_topmost()
            if not was_completed:
                self._flash_start = time.monotonic()
            if not self._fg_watch_timer.isActive():
                self._fg_watch_timer.start()
        else:
            self._bg_waiting_alert = False
            self._flash_start = 0.0
            self._fg_watch_timer.stop()
            if self._running:
                self._breath_start = time.monotonic()
        self._ensure_timer()
        self.update()

    def mark_turn_completed(self, *, force: bool = False, bg_waiting: bool = False) -> None:
        """Flash once then hold solid highlight until user double-clicks or returns to Antigravity."""
        if self._waiting:
            return
        in_fg = is_antigravity_in_foreground()
        if not force and not bg_waiting and in_fg:
            return
        if self._completed:
            # Already holding steady highlight (e.g. a 2nd parallel task just finished): flash once again
            if bg_waiting:
                self._bg_waiting_alert = True
            self._trigger_flash()
            return
        self._wait_for_unfocus_first = bool(force and in_fg and not bg_waiting)
        self.set_completed(True, bg_waiting=bg_waiting)

    def _check_foreground_dismiss(self) -> None:
        if not self._completed:
            self._fg_watch_timer.stop()
            return
        in_fg = is_antigravity_in_foreground()
        # Keep highlight alive when alerting for a background parallel tab while Antigravity is already focused
        if self._bg_waiting_alert:
            if not in_fg:
                self._lift_host_topmost()
            return
        if self._wait_for_unfocus_first:
            if not in_fg:
                self._wait_for_unfocus_first = False
            return
        if in_fg:
            self.set_completed(False)
            return
        # Keep the highlighted capsule visibly above fullscreen video players without stealing focus
        self._lift_host_topmost()

    def set_activity_hint(self, running: bool) -> None:
        was = self._running
        self._running = bool(running)
        if self._running:
            # Only clear completion highlight on new activity if user is back in Antigravity
            if is_antigravity_in_foreground() and not self._bg_waiting_alert:
                self.set_completed(False)
            if not was:
                self._breath_start = time.monotonic()
        elif was and not self._running:
            self.mark_turn_completed(force=False)
        self._ensure_timer()
        self.update()

    def update_data(self, snap: LiveSnapshot | None) -> None:
        if snap is None:
            self._offline = True
            self._running = False
            self._prev_running_ids.clear()
            self._prev_bg_waiting_ids.clear()
            self._ensure_timer()
            self.update()
            return
        self._offline = False
        if self._quota_pool_override in {"gemini", "other"}:
            q5, r5 = snap.quota_for_group(self._quota_pool_override, "5h")
            qw, rw = snap.quota_for_group(self._quota_pool_override, "week")
            if q5 is None:
                q5, r5 = snap.quota_for("5h")
            if qw is None:
                qw, rw = snap.quota_for("week")
        else:
            q5, r5 = snap.quota_for("5h")
            qw, rw = snap.quota_for("week")
        self._quota_5h = q5
        self._quota_5h_reset = r5
        self._quota_week = qw
        self._quota_week_reset = rw
        if snap.display_rate is not None and snap.display_rate > 0:
            self._speed_tps = snap.display_rate
        self._ctx_tokens = snap.context_used_tokens
        self._ctx_pct = snap.context_pct

        # Track ALL parallel running conversations, not just the single active tab
        cur_running_ids = set(snap.running_conversation_ids)
        if snap.running and snap.conversation_id:
            cur_running_ids.add(snap.conversation_id)
        finished_ids = self._prev_running_ids - cur_running_ids
        self._prev_running_ids = cur_running_ids

        # Track native approval waits across both active and background parallel conversations
        all_waiting_ids = set(snap.waiting_conversation_ids)
        if snap.waiting_for_user and snap.conversation_id:
            all_waiting_ids.add(snap.conversation_id)
        bg_waiting_ids = {cid for cid in all_waiting_ids if cid != snap.conversation_id}
        new_bg_waiting = bg_waiting_ids - self._prev_bg_waiting_ids
        self._prev_bg_waiting_ids = bg_waiting_ids

        # Track background unread bell badges (lastModifiedTime > lastUserViewTime on another chat)
        bg_unread_ids = {cid for cid in snap.unread_conversation_ids if cid != snap.conversation_id}
        if not self._unread_initialized:
            self._unread_initialized = True
            self._prev_bg_unread_ids = set(bg_unread_ids)
            new_bg_unread: set[str] = set()
        else:
            new_bg_unread = bg_unread_ids - self._prev_bg_unread_ids
            self._prev_bg_unread_ids = set(bg_unread_ids)

        was_running = self._running
        self._running = bool(snap.any_running)
        in_fg = is_antigravity_in_foreground()

        if self._bg_waiting_alert and not self._handoff_hold and not bg_waiting_ids and not bg_unread_ids:
            # User switched to / resolved the background conversation's prompt or unread bell
            self.set_completed(False)

        title_map = {cid: title for cid, title in (snap.conversations or [])}

        if not self._waiting:
            if new_bg_waiting:
                # A background parallel tab hit a native approval prompt: flash & hold even if Antigravity is focused!
                target_cid = next(iter(new_bg_waiting))
                self.set_alert_target(target_cid, title_map.get(target_cid, ""))
                self.mark_turn_completed(force=False, bg_waiting=True)
            elif new_bg_unread:
                # Another parallel conversation just finished / asked a question (blue bell badge 🔔)
                target_cid = next(iter(new_bg_unread))
                self.set_alert_target(target_cid, title_map.get(target_cid, ""))
                self.mark_turn_completed(force=False, bg_waiting=True)
            elif all_waiting_ids and not in_fg:
                # Any conversation waiting for approval while user is away (e.g. watching a movie)
                target_cid = next(iter(all_waiting_ids))
                self.set_alert_target(target_cid, title_map.get(target_cid, snap.title))
                self.mark_turn_completed(force=False, bg_waiting=False)
            elif finished_ids or (was_running and not self._running):
                # At least one parallel task just finished -> flash once then hold steady highlight
                target_cid = next(iter(finished_ids)) if finished_ids else snap.conversation_id
                self.set_alert_target(target_cid, title_map.get(target_cid, snap.title))
                self.mark_turn_completed(force=False, bg_waiting=False)
            elif self._running and not was_running:
                if in_fg and not self._bg_waiting_alert:
                    self.set_completed(False)
                self._breath_start = time.monotonic()

        self._ensure_timer()
        self.update()

    def _is_flashing(self) -> bool:
        return self._flash_start > 0.0 and (time.monotonic() - self._flash_start) < self.FLASH_DURATION_SEC

    def _ensure_timer(self) -> None:
        target_exp = 1.0 if self._want_expanded() else 0.0
        target_hl = 1.0 if (self._waiting or self._completed) else 0.0
        need_expand_anim = abs(self._expand_progress - target_exp) > 0.005
        need_hl_anim = abs(self._highlight_level - target_hl) > 0.005 or self._is_flashing()
        need_glow_anim = self._running or self._waiting or self._glow_level > 0.005
        if (need_expand_anim or need_hl_anim or need_glow_anim) and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not (need_expand_anim or need_hl_anim or need_glow_anim) and self._anim_timer.isActive():
            self._anim_timer.stop()

    def _tick(self) -> None:
        dirty = False
        # 1. Ultra-slow 8.4s breathing glow (0 -> 1 -> 0) only when running or waiting
        if self._running or self._waiting:
            elapsed = time.monotonic() - self._breath_start
            target_glow = 0.5 - 0.5 * math.cos(2.0 * math.pi * elapsed / self.BREATH_PERIOD_SEC)
            self._glow_level += (target_glow - self._glow_level) * 0.22
            dirty = True
        elif self._glow_level > 0.004:
            self._glow_level *= 0.86
            if self._glow_level <= 0.004:
                self._glow_level = 0.0
            dirty = True

        # 2. Highlight animation: crisp single flash pulse (0.62s) -> steady solid highlight
        if self._completed and not self._waiting and self._flash_start > 0.0:
            ft = time.monotonic() - self._flash_start
            if ft < 0.16:
                self._highlight_level = min(1.0, ft / 0.16)
            elif ft < 0.36:
                self._highlight_level = 1.0 - 0.72 * ((ft - 0.16) / 0.20)
            elif ft < self.FLASH_DURATION_SEC:
                self._highlight_level = 0.28 + 0.72 * ((ft - 0.36) / (self.FLASH_DURATION_SEC - 0.36))
            else:
                self._highlight_level = 1.0
                self._flash_start = 0.0
            dirty = True
        else:
            target_hl = 1.0 if (self._waiting or self._completed) else 0.0
            if abs(self._highlight_level - target_hl) > 0.005:
                step_hl = 0.24 if target_hl > self._highlight_level else 0.16
                self._highlight_level += (target_hl - self._highlight_level) * step_hl
                if abs(self._highlight_level - target_hl) <= 0.012:
                    self._highlight_level = target_hl
                dirty = True

        # 3. Smooth top-anchored downward drawer slide
        target_exp = 1.0 if self._want_expanded() else 0.0
        if abs(self._expand_progress - target_exp) > 0.005:
            step = 0.26 if target_exp > self._expand_progress else 0.22
            self._expand_progress += (target_exp - self._expand_progress) * step
            if abs(self._expand_progress - target_exp) <= 0.015:
                self._expand_progress = target_exp
            cw = self._scaled_w()
            ch = self._scaled_compact_h()
            eh = self._scaled_expanded_h()
            new_h = ch + int(round((eh - ch) * self._expand_progress))
            if new_h != self.height() or cw != self.width():
                # Only height grows downward; parent window top Y stays completely pinned!
                self.setFixedSize(cw, new_h)
                if self.parentWidget() is not None:
                    self.parentWidget().setFixedSize(cw, new_h)
                self.geometry_changed.emit()
            dirty = True

        if dirty:
            self.update()
        self._ensure_timer()

    def enterEvent(self, event: QEvent) -> None:
        self._leave_timer.stop()
        self._hovered = True
        self._ensure_timer()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        QToolTip.hideText()
        self._leave_timer.start()
        super().leaveEvent(event)

    def event(self, ev: QEvent) -> bool:
        if ev.type() == QEvent.Type.ToolTip:
            # Show the rich telemetry tooltip ONLY when hovering over the lower expanded drawer
            pos = ev.pos()
            if (
                self._detail_tooltip
                and self._expand_progress >= 0.45
                and pos.y() >= self._scaled_compact_h() - 2
            ):
                QToolTip.showText(ev.globalPos(), self._detail_tooltip, self)
            else:
                QToolTip.hideText()
            return True
        return super().event(ev)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.position().y() < self._scaled_compact_h() - 2:
            QToolTip.hideText()
        event.ignore()

    def _on_leave_settled(self) -> None:
        self._hovered = False
        self._ensure_timer()

    def sizeHint(self) -> QSize:
        ch = self._scaled_compact_h()
        eh = self._scaled_expanded_h()
        h = ch + int(round((eh - ch) * self._expand_progress))
        return QSize(self._scaled_w(), h)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        s = self._scale
        w = float(self.width())
        h = float(self.height())
        accent, glow_key = _accent_for_5h(self._quota_5h, offline=self._offline)

        # 1. Pure matte-black outer shell: top stays true semicircle,
        # bottom smoothly keeps the matching rounded pill corner (~31px at 244px width, aligned with white bar)
        edge = max(1.15, 1.35 * s)
        top_h = float(self._scaled_compact_h())
        outer_top_rect = QRectF(edge, edge, w - edge * 2.0, top_h - edge * 2.0)
        top_r = outer_top_rect.height() / 2.0
        bottom_r = top_r * (1.0 - self._expand_progress) + min(top_r, 31.0 * s) * self._expand_progress
        outer_rect = QRectF(edge, edge, w - edge * 2.0, h - edge * 2.0)
        outer_path = _build_drawer_outer_path(outer_rect, top_r, bottom_r)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#020203"))
        painter.drawPath(outer_path)

        # 2. Inner capsule fill — strictly concentric uniform inset from outer_top_rect
        #    so the black ring between inner pill and outer 5h arc is 100% uniform at every angle!
        ring_gap = self.BASE_RING_GAP * s
        inner_rect = outer_top_rect.adjusted(ring_gap, ring_gap, -ring_gap, -ring_gap)
        inner_r = inner_rect.height() / 2.0
        hl = max(0.0, min(1.0, self._highlight_level))
        if self._glow_level > 0.004 and hl < 0.995:
            pm = self._glow_pixmaps.get(glow_key)
            if pm is not None and not pm.isNull():
                painter.save()
                clip = QPainterPath()
                clip.addRoundedRect(inner_rect, inner_r, inner_r)
                painter.setClipPath(clip)
                painter.setOpacity(max(0.0, min(1.0, self._glow_level * (1.0 - hl))))
                painter.drawPixmap(inner_rect.toRect(), pm)
                painter.restore()
        if hl > 0.004:
            painter.save()
            inner_path = QPainterPath()
            inner_path.addRoundedRect(inner_rect, inner_r, inner_r)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setOpacity(hl)
            painter.setBrush(accent)
            painter.drawPath(inner_path)
            painter.restore()

        # 3. Upper-arc 5h quota progress rim (exact concentric track along outer_top_rect)
        q5_frac = 0.0 if self._offline else (1.0 if self._quota_5h is None else max(0.0, min(1.0, self._quota_5h / 100.0)))
        if q5_frac > 0.002:
            painter.save()
            arc_path = _build_top_progress_arc(outer_top_rect, top_r, q5_frac)
            painter.setPen(QPen(accent, max(1.3, 1.75 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(arc_path)
            painter.restore()

        # 4. Top primary metrics (fixed inside top capsule, NEVER shifts when drawer opens)
        #    Left: 5h quota % | Right: default 5h reset countdown ("4:30"), click top capsule to toggle "⚡ 94.5 t/s"
        pct_str = tr("capsule_offline") if self._offline else (f"{self._quota_5h:.0f}%" if self._quota_5h is not None else "—%")
        dark_inv = QColor("#050506")
        base_main_fg = QColor("#F8FAFC") if not self._offline else QColor("#9CA3AF")
        base_reset_fg = QColor("#F8FAFC") if self._running else QColor("#E5E7EB")
        base_bolt_fg = accent if (self._running and not self._offline) else COLOR_IDLE_BOLT
        base_spd_fg = QColor("#F8FAFC") if (self._running and not self._offline) else COLOR_IDLE_TEXT

        main_fg = _lerp_color(base_main_fg, dark_inv, hl)
        reset_fg = _lerp_color(base_reset_fg, dark_inv, hl)
        bolt_fg = _lerp_color(base_bolt_fg, dark_inv, hl)
        spd_fg = _lerp_color(base_spd_fg, dark_inv, hl)

        painter.setFont(self._font_big)
        big_w = painter.fontMetrics().horizontalAdvance(pct_str)
        top_cy = inner_rect.center().y() + 0.5 * s
        # Two-column grid calibrated to D-DIN-PRO mockup (left col centered ~0.308*W, right icons at ~0.517*W)
        left_cx = w * 0.308
        big_x = max(inner_rect.left() + 9.0 * s, left_cx - big_w / 2.0)

        if self._top_right_mode == "reset":
            reset_str = self._format_5h_reset_hm()
            painter.setFont(self._font_reset)
            reset_w = painter.fontMetrics().horizontalAdvance(reset_str)
            right_cx = w * 0.700
            reset_x = max(big_x + big_w + 9.0 * s, right_cx - reset_w / 2.0)

            painter.setFont(self._font_big)
            painter.setPen(main_fg)
            painter.drawText(
                QRectF(big_x, inner_rect.top() + 0.4 * s, big_w + 6.0 * s, inner_rect.height() + 1.0 * s),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                pct_str,
            )

            painter.setFont(self._font_reset)
            painter.setPen(reset_fg)
            painter.drawText(
                QRectF(reset_x, inner_rect.top() + 0.6 * s, reset_w + 6.0 * s, inner_rect.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                reset_str,
            )
        else:
            if self._offline:
                spd_num = "—"
            elif self._running and self._speed_tps is not None and self._speed_tps > 0:
                spd_num = f"{self._speed_tps:.1f}"
            else:
                spd_num = "0.0"
            spd_unit = " t/s"
            painter.setFont(self._font_speed_num)
            num_w = painter.fontMetrics().horizontalAdvance(spd_num)
            painter.setFont(self._font_speed_unit)
            unit_w = painter.fontMetrics().horizontalAdvance(spd_unit)

            bolt_h = 18.0 * s
            bolt_w = bolt_h * 0.68
            gap2 = 6.0 * s
            bolt_left = max(big_x + big_w + 7.5 * s, w * 0.515)
            # Keep right text comfortably inside the inner capsule curve
            max_right = inner_rect.right() - 10.0 * s
            overflow = (bolt_left + bolt_w + gap2 + num_w + unit_w) - max_right
            if overflow > 0:
                bolt_left -= min(overflow, max(0.0, bolt_left - (big_x + big_w + 5.0 * s)))

            painter.setFont(self._font_big)
            painter.setPen(main_fg)
            painter.drawText(
                QRectF(big_x, inner_rect.top() + 0.4 * s, big_w + 6.0 * s, inner_rect.height() + 1.0 * s),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                pct_str,
            )

            bolt_cx = bolt_left + bolt_w / 2.0
            _draw_lightning(painter, bolt_cx, top_cy, bolt_h, bolt_fg)

            spd_x = bolt_left + bolt_w + gap2
            painter.setFont(self._font_speed_num)
            painter.setPen(spd_fg)
            painter.drawText(
                QRectF(spd_x, inner_rect.top() + 0.6 * s, num_w + 4.0 * s, inner_rect.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                spd_num,
            )
            painter.setFont(self._font_speed_unit)
            painter.setPen(spd_fg)
            painter.drawText(
                QRectF(spd_x + num_w, inner_rect.top() + 1.0 * s, unit_w + 5.0 * s, inner_rect.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                spd_unit,
            )

        # 5. Lower drawer metrics (enlarged 32.8px drawer + 19.0px crisp sub-numbers matching updated mockup)
        if self._expand_progress > 0.28 and h > top_h + 2.0:
            drawer_alpha = max(0.0, min(1.0, (self._expand_progress - 0.28) / 0.72))
            painter.save()
            painter.setClipPath(outer_path)
            painter.setClipRect(QRectF(0.0, top_h - 1.5 * s, w, max(0.0, h - top_h + 1.5 * s)), Qt.ClipOperation.IntersectClip)
            painter.setOpacity(drawer_alpha)

            drawer_top = top_h - 0.8 * s
            drawer_h = max(0.0, (h - edge - 2.2 * s) - drawer_top)
            drawer_cy = drawer_top + drawer_h * 0.50

            week_str = f"{self._quota_week:.0f}%" if self._quota_week is not None else "—%"
            show_reset = self._top_right_mode == "reset"
            right_str = self._format_week_reset() if show_reset else (format_tokens(self._ctx_tokens) if self._ctx_tokens > 0 else "0")

            painter.setFont(self._font_sub)
            fm_sub = painter.fontMetrics()
            week_w = fm_sub.horizontalAdvance(week_str)
            right_w = fm_sub.horizontalAdvance(right_str)

            icon_sz = 16.5 * s
            igap = 6.2 * s
            week_col = _accent_for_week(self._quota_week)

            # Left column: calendar icon left edge aligned directly with 100% left edge (0.138*W)
            cal_x = w * 0.138
            _draw_calendar_icon(painter, cal_x, drawer_cy - icon_sz * 0.48, icon_sz, week_col)
            painter.setPen(QColor("#F8FAFC"))
            painter.drawText(
                QRectF(cal_x + icon_sz + igap, drawer_top, week_w + 5.0 * s, drawer_h),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                week_str,
            )

            if show_reset:
                # Reset countdown mode: 3D.10h centered cleanly in right column (~0.701*W)
                sub_x2 = max(cal_x + icon_sz + igap + week_w + 10.0 * s, w * 0.701 - right_w / 2.0)
                max_r = w - 16.0 * s
                if sub_x2 + right_w > max_r:
                    sub_x2 = max(cal_x + icon_sz + igap + week_w + 8.0 * s, max_r - right_w)
                painter.setPen(QColor("#F8FAFC"))
                painter.drawText(
                    QRectF(sub_x2, drawer_top, right_w + 6.0 * s, drawer_h),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    right_str,
                )
            else:
                # Token mode: ⇅ icon pinned at 0.506*W with enlarged 198.2k cleanly fitted inside right margin
                ctx_col = _accent_for_context(self._ctx_pct)
                arr_x = max(cal_x + icon_sz + igap + week_w + 8.0 * s, w * 0.506)
                arr_gap = 4.8 * s
                max_r = w - 15.0 * s
                overflow = (arr_x + icon_sz + arr_gap + right_w) - max_r
                if overflow > 0:
                    arr_x = max(cal_x + icon_sz + igap + week_w + 6.0 * s, arr_x - overflow)
                _draw_arrows_icon(painter, arr_x, drawer_cy - icon_sz * 0.48, icon_sz, ctx_col)
                painter.setPen(QColor("#F8FAFC"))
                painter.drawText(
                    QRectF(arr_x + icon_sz + arr_gap, drawer_top, right_w + 6.0 * s, drawer_h),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    right_str,
                )
            painter.restore()

        # 6. Bottom weekly-quota white progress line (exact straight span aligned with outer shell bottom edge)
        left_x = outer_top_rect.left() + top_r
        right_x = outer_top_rect.right() - top_r
        track_w = max(0.0, right_x - left_x)
        line_y = outer_rect.bottom()
        line_thick = max(1.3, 1.75 * s)
        week_frac = 0.0 if self._offline else (1.0 if self._quota_week is None else max(0.0, min(1.0, self._quota_week / 100.0)))
        fill_w = track_w * week_frac
        if fill_w >= 1.0:
            painter.setPen(QPen(QColor(255, 255, 255, 240), line_thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(right_x - fill_w, line_y), QPointF(right_x, line_y))


class ApprovalBubbleWindow(QWidget):
    """Detached floating approval bubble + 4 native-aligned action pills anchored above the capsule."""

    decision_made = Signal(str, str, str)  # request_id, decision, reason
    notice_closed = Signal()

    TAIL_H = 10

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(tr("win_approval_title"))

        self._request: ApprovalRequest | None = None
        self._info_only: bool = False
        self._persistent_handoff: bool = False
        self._handoff_ts: float = 0.0
        self._notice_cid: str = ""
        self._notice_title_hint: str = ""
        self._detail_expanded: bool = False
        self._anchor_rect: QRect | None = None

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._hide_info_only)

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, self.TAIL_H + 2)
        root.setSpacing(7)

        # Expandable detail & inline redirect panel (shown when clicking ···)
        self.detail_panel = QWidget()
        self.detail_panel.setMaximumWidth(316)
        self.detail_panel.setStyleSheet(
            "QWidget#detailPanel{"
            "background:#07080A;border:1px solid rgba(255,255,255,26);border-radius:14px;"
            "}"
        )
        self.detail_panel.setObjectName("detailPanel")
        dp_lay = QVBoxLayout(self.detail_panel)
        dp_lay.setContentsMargins(10, 9, 10, 9)
        dp_lay.setSpacing(7)

        self.detail_label = QLabel("")
        self.detail_label.setWordWrap(True)
        self.detail_label.setStyleSheet(
            "QLabel{"
            "background:rgba(255,255,255,14);color:#E5E7EB;border-radius:8px;padding:6px 8px;"
            "font-family:'Cascadia Mono','Consolas','HarmonyOS Sans SC','Microsoft YaHei UI';font-size:11px;"
            "}"
        )
        dp_lay.addWidget(self.detail_label)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)
        self.redirect_input = QLineEdit()
        self.redirect_input.setPlaceholderText(tr("bubble_redirect_placeholder"))
        self.redirect_input.setStyleSheet(
            "QLineEdit{"
            "background:rgba(255,255,255,18);color:#FFFFFF;border:1px solid rgba(255,255,255,26);"
            "border-radius:12px;padding:4px 10px;font-family:'HarmonyOS Sans SC','Microsoft YaHei UI';font-size:11px;"
            "}"
            "QLineEdit:focus{border:1px solid #C6F836;}"
        )
        self.redirect_input.returnPressed.connect(self._submit_redirect_deny)
        input_row.addWidget(self.redirect_input, 1)

        self.btn_main_win = QPushButton(tr("bubble_main_win"))
        self.btn_main_win.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_main_win.setStyleSheet(
            "QPushButton{"
            "background:rgba(255,255,255,24);color:#F3F4F6;border:none;border-radius:12px;"
            "padding:4px 10px;font-family:'HarmonyOS Sans SC','Microsoft YaHei UI';font-size:11px;"
            "}"
            "QPushButton:hover{background:#C6F836;color:#050506;font-weight:600;}"
        )
        self.btn_main_win.clicked.connect(self._hand_off_to_main_window)
        input_row.addWidget(self.btn_main_win)
        dp_lay.addLayout(input_row)

        self.detail_panel.hide()
        root.addWidget(self.detail_panel, 0, Qt.AlignmentFlag.AlignHCenter)

        # Top row of 4 action pills aligned with Antigravity's real approval options
        self.btn_row_widget = QWidget()
        btn_row = QHBoxLayout(self.btn_row_widget)
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.setSpacing(6)

        pill_qss = (
            "QPushButton{"
            "background:#050506;color:#F3F4F6;border:1px solid rgba(255,255,255,16);border-radius:14px;"
            "padding:4px 12px;font-family:'HarmonyOS Sans SC','Microsoft YaHei UI';font-size:12px;font-weight:500;"
            "}"
            "QPushButton:hover{background:#C6F836;color:#050506;border:1px solid #C6F836;font-weight:600;}"
            "QPushButton:pressed{background:#A5D924;color:#050506;}"
        )
        deny_qss = (
            "QPushButton{"
            "background:#050506;color:#F3F4F6;border:1px solid rgba(255,255,255,16);border-radius:14px;"
            "padding:4px 12px;font-family:'HarmonyOS Sans SC','Microsoft YaHei UI';font-size:12px;font-weight:500;"
            "}"
            "QPushButton:hover{background:#FF453A;color:#FFFFFF;border:1px solid #FF453A;font-weight:600;}"
            "QPushButton:pressed{background:#DC2626;color:#FFFFFF;}"
        )

        self.btn_allow_once = QPushButton(tr("bubble_allow_once"))
        self.btn_allow_session = QPushButton(tr("bubble_allow_session"))
        self.btn_deny = QPushButton(tr("bubble_deny"))
        self.btn_more = QPushButton("···")

        self.btn_allow_once.setStyleSheet(pill_qss)
        self.btn_allow_session.setStyleSheet(pill_qss)
        self.btn_deny.setStyleSheet(deny_qss)
        self.btn_more.setStyleSheet(pill_qss)

        for b in (self.btn_allow_once, self.btn_allow_session, self.btn_deny, self.btn_more):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(28)
            btn_row.addWidget(b)

        self.btn_allow_once.clicked.connect(lambda: self._emit_decision("allow", ""))
        self.btn_allow_session.clicked.connect(lambda: self._emit_decision("allow_session", ""))
        self.btn_deny.clicked.connect(lambda: self._emit_decision("deny", tr("bubble_deny_reason")))
        self.btn_more.clicked.connect(self._toggle_detail)

        root.addWidget(self.btn_row_widget, 0, Qt.AlignmentFlag.AlignHCenter)

        # Two-line black speech bubble container (drawn with custom rounded pill + tail in paintEvent)
        self.bubble_box = QWidget()
        self.bubble_box.setMinimumWidth(268)
        self.bubble_box.setMaximumWidth(320)
        self.bubble_box.setCursor(Qt.CursorShape.PointingHandCursor)
        b_lay = QVBoxLayout(self.bubble_box)
        b_lay.setContentsMargins(20, 9, 20, 9)
        b_lay.setSpacing(2)

        self.bubble_sub = QLabel(tr("bubble_default_title"))
        self.bubble_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bubble_sub.setStyleSheet(
            "QLabel{background:transparent;color:#9CA3AF;font-family:'HarmonyOS Sans SC','Microsoft YaHei UI';font-size:11px;}"
        )
        self.bubble_main = QLabel("")
        self.bubble_main.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bubble_main.setWordWrap(True)
        self.bubble_main.setStyleSheet(
            "QLabel{background:transparent;color:#FFFFFF;font-family:'HarmonyOS Sans SC','Microsoft YaHei UI';font-size:13px;font-weight:500;}"
        )
        b_lay.addWidget(self.bubble_sub)
        b_lay.addWidget(self.bubble_main)

        root.addWidget(self.bubble_box, 0, Qt.AlignmentFlag.AlignHCenter)

    def apply_language(self) -> None:
        self.setWindowTitle(tr("win_approval_title"))
        self.redirect_input.setPlaceholderText(tr("bubble_redirect_placeholder"))
        self.btn_main_win.setText(tr("bubble_main_win"))
        self.btn_allow_once.setText(tr("bubble_allow_once"))
        self.btn_allow_session.setText(tr("bubble_allow_session"))
        self.btn_deny.setText(tr("bubble_deny"))
        if self._request is None:
            self.bubble_sub.setText(tr("bubble_default_title"))
        if self.isVisible():
            self.adjustSize()
            if self._anchor_rect is not None:
                self.reposition(self._anchor_rect)

    def show_approval(self, req: ApprovalRequest, anchor_rect: QRect) -> None:
        self._auto_hide_timer.stop()
        self._request = req
        self._info_only = False
        self._persistent_handoff = False
        self._notice_cid = req.conversation_id or ""
        self._notice_title_hint = ""
        self._detail_expanded = False
        self._anchor_rect = QRect(anchor_rect)

        self.apply_language()
        self.bubble_sub.setText(req.title or tr("bubble_default_title"))
        self.bubble_sub.show()
        target = (req.target or req.tool_name or tr("bubble_default_target")).strip()
        if len(target) > 44:
            target = target[:43] + "…"
        self.bubble_main.setText(target)
        self.detail_label.setText((req.detail or tr("bubble_tool_prefix", tool=req.tool_name)).strip()[:420])
        self.redirect_input.clear()
        self.detail_panel.hide()
        self.btn_row_widget.show()
        self.adjustSize()
        self.reposition(anchor_rect)
        self.show()
        self.adjustSize()
        self.reposition(anchor_rect)
        self.raise_()
        self.repaint()
        raise_window_topmost_no_activate(int(self.winId()), ensure_visible=True)
        # Second-pass topmost lift after Windows DWM commits the newly shown translucent layer
        QTimer.singleShot(60, self._reassert_topmost)

    def _reassert_topmost(self) -> None:
        if self.isVisible():
            if self._anchor_rect is not None:
                self.reposition(self._anchor_rect)
            self.raise_()
            raise_window_topmost_no_activate(int(self.winId()), ensure_visible=True)

    def show_notice(
        self,
        message: str,
        anchor_rect: QRect,
        *,
        duration_ms: int = 4200,
        sub_title: str = "",
        conversation_id: str = "",
        title_hint: str = "",
        persistent: bool = False,
    ) -> None:
        # Never overwrite an active 4-pill approval prompt
        if self._request is not None and not self._info_only and self.isVisible():
            return
        self._auto_hide_timer.stop()
        self._request = None
        self._info_only = True
        self._persistent_handoff = bool(persistent)
        self._handoff_ts = time.monotonic() if persistent else 0.0
        self._notice_cid = (conversation_id or "").strip()
        self._notice_title_hint = (title_hint or "").strip()
        self._detail_expanded = False
        self._anchor_rect = QRect(anchor_rect)
        if sub_title:
            self.bubble_sub.setText(sub_title)
            self.bubble_sub.show()
        else:
            self.bubble_sub.hide()
        clean_msg = (message or "").strip()
        if len(clean_msg) > 46:
            clean_msg = clean_msg[:45] + "…"
        self.bubble_main.setText(clean_msg)
        self.detail_panel.hide()
        self.btn_row_widget.hide()
        self.adjustSize()
        self.reposition(anchor_rect)
        self.show()
        self.adjustSize()
        self.reposition(anchor_rect)
        self.raise_()
        self.repaint()
        raise_window_topmost_no_activate(int(self.winId()), ensure_visible=True)
        # Second-pass topmost lift after Windows DWM commits the newly shown translucent layer
        QTimer.singleShot(60, self._reassert_topmost)
        if not persistent and duration_ms > 0:
            self._auto_hide_timer.start(duration_ms)

    def dismiss_handoff_if_active(self) -> None:
        if self._info_only and self._persistent_handoff:
            self._hide_info_only()

    def clear_approval(self, request_id: str) -> None:
        if not request_id:
            return
        if self._request is not None and self._request.request_id == request_id:
            self._request = None
            self._detail_expanded = False
            self.detail_panel.hide()
            self.hide()

    def _hide_info_only(self) -> None:
        if self._info_only:
            self._info_only = False
            self._persistent_handoff = False
            self._notice_cid = ""
            self._notice_title_hint = ""
            self.hide()
            self.notice_closed.emit()

    def _emit_decision(self, decision: str, reason: str) -> None:
        req = self._request
        self._request = None
        self._detail_expanded = False
        self.detail_panel.hide()
        self.hide()
        if req is not None:
            self.decision_made.emit(req.request_id, decision, reason)

    def _submit_redirect_deny(self) -> None:
        msg = self.redirect_input.text().strip()
        reason = tr("bubble_redirect_reason", msg=msg) if msg else tr("bubble_deny_reason")
        self._emit_decision("deny", reason)

    def _hand_off_to_main_window(self) -> None:
        cid = self._request.conversation_id if self._request is not None else ""
        self._emit_decision("ask", tr("bubble_handoff_reason"))
        bring_antigravity_to_front(conversation_id=cid)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        cid = self._request.conversation_id if self._request is not None else self._notice_cid
        hint = self._notice_title_hint
        if cid or hint or self._request is not None or self._info_only:
            bring_antigravity_to_front(conversation_id=cid, title_hint=hint)
            if self._info_only:
                self._hide_info_only()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _toggle_detail(self) -> None:
        self._detail_expanded = not self._detail_expanded
        self.detail_panel.setVisible(self._detail_expanded)
        self.adjustSize()
        if self._anchor_rect is not None:
            self.reposition(self._anchor_rect)
        if self._detail_expanded:
            self.activateWindow()
            self.redirect_input.setFocus()

    def reposition(self, anchor_rect: QRect) -> None:
        self._anchor_rect = QRect(anchor_rect)
        screen = QApplication.screenAt(anchor_rect.center()) or QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x = anchor_rect.center().x() - self.width() // 2
        y = anchor_rect.top() - self.height() - 3
        x = max(area.left() + 4, min(x, area.right() - self.width() - 4))
        if y < area.top() + 4:
            y = anchor_rect.bottom() + 6
        self.move(x, y)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.bubble_box.geometry().contains(event.position().toPoint()):
                cid = self._request.conversation_id if self._request is not None else self._notice_cid
                bring_antigravity_to_front(conversation_id=cid, title_hint=self._notice_title_hint)
                if self._info_only:
                    self._hide_info_only()
                return
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        b_rect = QRectF(self.bubble_box.geometry())
        if b_rect.width() <= 0 or b_rect.height() <= 0:
            return
        radius = min(b_rect.height() / 2.0, 23.0)
        path = QPainterPath()
        path.addRoundedRect(b_rect, radius, radius)

        # Down-right speech tail pointing toward the capsule
        tail_x = b_rect.right() - 44.0
        base_y = b_rect.bottom() - 2.0
        tail = QPainterPath()
        tail.addPolygon(
            QPolygonF(
                [
                    QPointF(tail_x - 8.0, base_y),
                    QPointF(tail_x + 8.0, base_y),
                    QPointF(tail_x + 2.0, base_y + self.TAIL_H),
                ]
            )
        )
        path = path.united(tail)

        painter.setPen(QPen(QColor(255, 255, 255, 16), 1.0))
        painter.setBrush(QColor("#050506"))
        painter.drawPath(path)
