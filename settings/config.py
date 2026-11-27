# -*- coding: utf-8 -*-
"""Clean, pet-free configuration store for AGY Capsule."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "capsule": {
        "telemetry_enabled": True,
        "use_language_server": True,
        "hud_enabled": True,
        "hud_mode": "floating",
        "hud_appearance": "minimal_glow",
        "hud_locked": False,
        "hud_x": None,
        "hud_y": None,
        "capsule_expand_mode": "hover",
        "capsule_scale": 0.47,
        "quota_pool_override": "auto",
        "language": "auto",
        "auto_allow_fg_sandbox": True,
        "auto_compact_enabled": True,
        "auto_compact_threshold_k": 350,
        "pinned_conversation": "",
        "meter_theme": "light",
        "meter_default_tab": "overview",
    },
}


def _merge_defaults(default: Any, value: Any) -> Any:
    if isinstance(default, dict):
        merged = deepcopy(default)
        if not isinstance(value, dict):
            return merged
        for key, default_value in default.items():
            if key in value:
                merged[key] = _merge_defaults(default_value, value[key])
        return merged
    if default is None:
        return value
    if type(value) is type(default):
        return value
    if isinstance(default, float) and isinstance(value, int) and not isinstance(value, bool):
        return float(value)
    return deepcopy(default)


class ConfigManager:
    """Small JSON-backed settings store with hot-reload detection."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._last_mtime_ns: int | None = None
        self.data = self._load()
        self._last_mtime_ns = self._stat_mtime_ns()

    def _stat_mtime_ns(self) -> int | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    @staticmethod
    def _read_mapping(path: Path) -> dict[str, Any]:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            return {}

    def _load(self) -> dict[str, Any]:
        raw = self._read_mapping(self.path)
        if not raw:
            raw = self._read_mapping(self.path.with_suffix(self.path.suffix + ".bak"))
        # Support reading legacy `agy` section seamlessly during migration
        if "capsule" not in raw and isinstance(raw.get("agy"), dict):
            raw = {**raw, "capsule": raw["agy"]}
        merged = _merge_defaults(DEFAULT_CONFIG, raw)
        merged["schema_version"] = DEFAULT_CONFIG["schema_version"]
        return merged

    def reload_if_external_change(self) -> bool:
        mtime_ns = self._stat_mtime_ns()
        if mtime_ns is None or mtime_ns == self._last_mtime_ns:
            return False
        raw = self._read_mapping(self.path)
        if not raw:
            return False
        if "capsule" not in raw and isinstance(raw.get("agy"), dict):
            raw = {**raw, "capsule": raw["agy"]}
        reloaded = _merge_defaults(DEFAULT_CONFIG, raw)
        reloaded["schema_version"] = DEFAULT_CONFIG["schema_version"]
        self.data = reloaded
        self._last_mtime_ns = mtime_ns
        return True

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        backup = self.path.with_suffix(self.path.suffix + ".bak")
        if self.path.is_file() and self._read_mapping(self.path):
            try:
                backup.write_bytes(self.path.read_bytes())
            except OSError:
                pass
        temporary = self.path.with_suffix(f"{self.path.suffix}.tmp")
        temporary.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)
        self._last_mtime_ns = self._stat_mtime_ns()

    def capsule(self) -> dict[str, Any]:
        section = self.data.get("capsule")
        if not isinstance(section, dict):
            section = deepcopy(DEFAULT_CONFIG["capsule"])
            self.data["capsule"] = section
        return section
