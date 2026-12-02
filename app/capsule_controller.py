# -*- coding: utf-8 -*-
"""Main controller for AGY Capsule · 灵动胶囊 (pure capsule, zero pet sprite bloat)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from agy.approval_bridge import ApprovalBridgeServer, bring_antigravity_to_front
from agy.hud_bar import HudBar
from agy.i18n import set_language, tr
from agy.service import TelemetryService
from agy.telemetry import TelemetryCollector
from agy.token_meter import TokenMeterWindow
from app.paths import AppPaths
from app.version import APP_NAME, ATTRIBUTION, VERSION
from settings.config import ConfigManager


class CapsuleController(QObject):
    """Coordinates the minimal glowing capsule, approval bridge, Token Meter, and system tray."""

    def __init__(self, paths: AppPaths, config: ConfigManager) -> None:
        super().__init__()
        self.paths = paths
        self.config = config
        settings = self.config.capsule()
        set_language(settings.get("language"))

        self.telemetry = TelemetryService(
            TelemetryCollector(
                use_language_server=bool(settings.get("use_language_server", True)),
                ledger_path=self.paths.ledger_path,
            ),
            parent=self,
        )
        self.telemetry.pinned_conversation = str(settings.get("pinned_conversation") or "")

        self.approval_bridge = ApprovalBridgeServer(parent=self)

        self.hud_bar = HudBar(
            settings=settings,
            on_open_meter=self.open_token_meter,
            on_refresh=self.telemetry.refresh_now,
            on_pin=self._pin_conversation,
            on_hide=self._hide_capsule,
            on_approval_decision=self.approval_bridge.resolve,
            on_restart=self.restart_app,
            on_quit=self.quit_app,
        )
        self.hud_bar.settings_changed.connect(self.config.save)
        self.hud_bar.language_changed.connect(lambda _lang: self._rebuild_tray_menu())

        self.approval_bridge.approval_requested.connect(
            self.hud_bar.show_approval_request, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.approval_cleared.connect(
            self.hud_bar.clear_approval_request, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.handoff_requested.connect(
            self.hud_bar.show_handoff_alert, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.bg_task_changed.connect(
            self.hud_bar.set_bg_task_active, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.turn_finished.connect(
            self.hud_bar.show_turn_notice, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.activity_ping.connect(
            self.hud_bar.set_activity_hint, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.restart_requested.connect(
            self.restart_app, Qt.ConnectionType.QueuedConnection
        )
        self.approval_bridge.start()

        icon = QIcon(str(self.paths.icon_path)) if self.paths.icon_path.is_file() else QIcon()
        self.token_meter = TokenMeterWindow(
            on_request_report=self.telemetry.request_report,
            on_toggle_subagents=self._set_include_subagents,
            icon=icon,
            initial_theme=str(settings.get("meter_theme") or "light"),
            default_tab=str(settings.get("meter_default_tab") or "overview"),
            on_theme_changed=lambda t: self._set_option("meter_theme", t),
            on_default_tab_changed=lambda tab: self._set_option("meter_default_tab", tab),
        )

        self.telemetry.live_updated.connect(self._on_live_snapshot)
        self.telemetry.report_ready.connect(self.token_meter.update_report)

        self._create_tray(icon)

        # Hot-sync external config edits from the Antigravity sidebar every 1.2s
        self._config_poll_timer = QTimer(self)
        self._config_poll_timer.setInterval(1200)
        self._config_poll_timer.timeout.connect(self._sync_external_config)
        self._config_poll_timer.start()

        self.hud_bar.restore_floating_position()
        if bool(settings.get("hud_enabled", True)):
            self.hud_bar.show()

        if bool(settings.get("telemetry_enabled", True)):
            self.telemetry.start()

    def _create_tray(self, icon: QIcon) -> None:
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(f"{APP_NAME} v{VERSION}\n{ATTRIBUTION}")
        self._tray_menu = QMenu()
        self._rebuild_tray_menu()
        self.tray.setContextMenu(self._tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _rebuild_tray_menu(self) -> None:
        if not hasattr(self, "_tray_menu") or self._tray_menu is None:
            return
        menu = self._tray_menu
        menu.clear()
        menu.addAction(tr("tray_show_top"), self.activate_from_shortcut)
        menu.addAction(tr("tray_back_agy"), bring_antigravity_to_front)
        menu.addAction(tr("tray_open_meter"), self.open_token_meter)
        menu.addAction(tr("tray_compact_now"), self.hud_bar._trigger_manual_compact)
        menu.addSeparator()
        menu.addAction(tr("tray_refresh"), self.telemetry.refresh_now)
        menu.addSeparator()
        menu.addAction(tr("tray_restart", app=APP_NAME), self.restart_app)
        menu.addAction(tr("tray_quit", app=APP_NAME), self.quit_app)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.activate_from_shortcut()

    def activate_from_shortcut(self) -> None:
        settings = self.config.capsule()
        settings["hud_enabled"] = True
        self.config.save()
        if not self.hud_bar.isVisible():
            self.hud_bar.restore_floating_position()
            self.hud_bar.show()
        self.hud_bar.raise_()

    def _hide_capsule(self) -> None:
        self._set_option("hud_enabled", False)
        self.hud_bar.hide_bubble()
        self.hud_bar.hide()

    def _set_option(self, key: str, value: object) -> None:
        self.config.capsule()[key] = value
        self.config.save()

    def _set_include_subagents(self, enabled: bool) -> None:
        self.telemetry.include_subagents = bool(enabled)
        self.telemetry.request_report()

    def _pin_conversation(self, conversation_id: str) -> None:
        self._set_option("pinned_conversation", conversation_id)
        self.telemetry.pinned_conversation = conversation_id
        self.telemetry.refresh_now()

    def _on_live_snapshot(self, snapshot) -> None:
        self.hud_bar.update_snapshot(snapshot)
        if self.token_meter.isVisible():
            self.token_meter.update_live(snapshot)

    def _sync_external_config(self) -> None:
        trigger = Path(__file__).resolve().parent.parent / ".restart_trigger"
        if trigger.is_file():
            try:
                trigger.unlink()
            except OSError:
                pass
            self.restart_app()
            return
        if not self.config.reload_if_external_change():
            return
        settings = self.config.capsule()
        pinned = str(settings.get("pinned_conversation") or "")
        if pinned != self.telemetry.pinned_conversation:
            self.telemetry.pinned_conversation = pinned
            self.telemetry.refresh_now()
        self.hud_bar.settings = settings
        self.hud_bar.apply_appearance()
        self._rebuild_tray_menu()
        want = bool(settings.get("hud_enabled", True))
        if want and not self.hud_bar.isVisible():
            self.hud_bar.restore_floating_position()
            self.hud_bar.show()
        elif not want and self.hud_bar.isVisible():
            self.hud_bar.hide_bubble()
            self.hud_bar.hide()
        if self.telemetry.last_snapshot is not None:
            self.hud_bar.update_snapshot(self.telemetry.last_snapshot)

    def open_token_meter(self) -> None:
        self.token_meter.update_live(self.telemetry.last_snapshot)
        self.token_meter.show()
        self.token_meter.raise_()
        self.token_meter.activateWindow()

    def restart_app(self) -> None:
        root = Path(__file__).resolve().parent.parent
        main_py = root / "main.py"
        py_exe = Path(sys.executable)
        pyw = py_exe.with_name("pythonw.exe")
        launcher = str(pyw if pyw.is_file() else py_exe)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        try:
            helper = (
                "import subprocess, sys, time; "
                "time.sleep(1.0); "
                "subprocess.Popen([sys.argv[1], sys.argv[2]], cwd=sys.argv[3], "
                "creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'DETACHED_PROCESS', 0), "
                "close_fds=True)"
            )
            subprocess.Popen(
                [launcher, "-c", helper, launcher, str(main_py), str(root)],
                cwd=str(root),
                creationflags=creationflags,
                close_fds=True,
            )
        except Exception:
            pass
        self.quit_app()

    def quit_app(self) -> None:
        self.config.save()
        self.approval_bridge.stop()
        self.telemetry.stop()
        self.hud_bar.hide_bubble()
        self.hud_bar.hide()
        self.token_meter.hide()
        self.tray.hide()
        QApplication.quit()
