from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP_DATA_DIR_NAME = "AgyCapsule"


@dataclass(frozen=True)
class AppPaths:
    """Paths for AGY Capsule (source or bundled)."""

    app_dir: Path
    bundle_dir: Path

    @classmethod
    def discover(cls) -> "AppPaths":
        project_root = Path(__file__).resolve().parents[1]
        if getattr(sys, "frozen", False):
            app_dir = Path(sys.executable).resolve().parent
            bundle_dir = Path(getattr(sys, "_MEIPASS", app_dir))
            return cls(app_dir=app_dir, bundle_dir=bundle_dir)
        return cls(app_dir=project_root, bundle_dir=project_root)

    @property
    def data_dir(self) -> Path:
        override = os.environ.get("AGY_CAPSULE_DATA_DIR")
        if override:
            return Path(override).expanduser().resolve()
        if getattr(sys, "frozen", False):
            local_app_data = os.environ.get("LOCALAPPDATA")
            if local_app_data:
                return Path(local_app_data) / APP_DATA_DIR_NAME
        return self.app_dir

    def ensure_user_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"

    @property
    def ledger_path(self) -> Path:
        return self.data_dir / "usage_ledger.json"

    @property
    def recovery_path(self) -> Path:
        return self.data_dir / "session_recovery.json"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def log_path(self) -> Path:
        return self.logs_dir / "agy-capsule.log"

    @property
    def crash_reports_dir(self) -> Path:
        return self.logs_dir / "crashes"

    @property
    def icon_path(self) -> Path:
        return self.bundle_dir / "icon.ico"

    @property
    def assets_dir(self) -> Path:
        return self.bundle_dir / "assets"
