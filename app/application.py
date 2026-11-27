# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app.capsule_controller import CapsuleController
from app.paths import AppPaths
from app.recovery import CrashRecovery, configure_logging
from app.single_instance import SingleInstance
from app.version import APP_NAME, VERSION
from app.windows_integration import register_application_restart
from settings.config import ConfigManager


def run(argv: list[str] | None = None) -> int:
    """Create the Qt application and launch AGY Capsule."""
    application = QApplication(argv if argv is not None else sys.argv)
    application.setQuitOnLastWindowClosed(False)
    register_application_restart()

    instance = SingleInstance()
    if not instance.acquire():
        return 0

    paths = AppPaths.discover()
    paths.ensure_user_dirs()
    configure_logging(paths.log_path)
    recovery = CrashRecovery(
        paths.recovery_path,
        paths.crash_reports_dir,
        version=VERSION,
    )
    recovery.begin()

    def handle_fatal(
        exc_type: type[BaseException],
        error: BaseException,
        tb: object,
    ) -> None:
        report = recovery.record_exception(exc_type, error, tb)
        logging.getLogger(__name__).critical("Fatal error saved to %s", report)
        try:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(
                None,
                f"{APP_NAME} 需要重新启动",
                f"{APP_NAME} 遇到了意外，已保存诊断记录：\n\n{report}",
            )
        finally:
            application.exit(1)

    sys.excepthook = handle_fatal
    config = ConfigManager(paths.config_path)

    try:
        controller = CapsuleController(paths, config)
    except BaseException:
        exc_type, error, tb = sys.exc_info()
        if exc_type is not None and error is not None:
            recovery.record_exception(exc_type, error, tb)
        instance.close()
        raise

    instance.set_activation_handler(controller.activate_from_shortcut)
    application.aboutToQuit.connect(instance.close)
    application.aboutToQuit.connect(recovery.finish)

    heartbeat = QTimer(application)
    heartbeat.timeout.connect(recovery.heartbeat)
    heartbeat.start(15_000)

    return application.exec()
