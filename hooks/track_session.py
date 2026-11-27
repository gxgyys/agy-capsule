# -*- coding: utf-8 -*-
"""Antigravity SessionStart hook handler.

IMPORTANT:
Only runs on SessionStart (when a brand-new conversation is created) and writes
to `new_session.json`. NEVER hook PreInvocation here — background parallel
conversations fire PreInvocation on every model step, which previously polluted
the active viewed conversation ID and inverted foreground/background detection.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def walk_up_to_parent(start_path: str | None, marker_dir_name: str) -> str:
    if not start_path or not isinstance(start_path, str):
        return ""
    cur = Path(start_path)
    for _ in range(10):
        parent = cur.parent
        if cur.name == marker_dir_name and parent.exists():
            return str(parent)
        if parent == cur:
            break
        cur = parent
    return ""


def resolve_app_data_dir(payload: dict) -> str:
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR")
    if env_dir:
        return env_dir
    for val, marker in (
        (os.environ.get("ANTIGRAVITY_EXECUTABLE_DATA_DIR"), "sidecar_data"),
        (os.environ.get("PLUGIN_DATA"), "plugin_data"),
        (payload.get("artifactDirectoryPath"), "brain"),
        (payload.get("transcriptPath"), "brain"),
    ):
        found = walk_up_to_parent(val, marker)
        if found:
            return found
    return str(Path.home() / ".gemini" / "antigravity")


def main() -> None:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        ev = str(payload.get("hookEventName") or "")
        # Strictly ignore PreInvocation even if an un-restarted client still has an old hook cached
        if "preinvocation" in ev.lower():
            sys.stdout.write("{}\n")
            sys.stdout.flush()
            return

        conversation_id = str(payload.get("conversationId") or "").strip()
        if conversation_id:
            app_data = Path(resolve_app_data_dir(payload))
            out_dir = app_data / "sidecar_data" / "agy-capsule"
            out_dir.mkdir(parents=True, exist_ok=True)
            ws = payload.get("workspacePaths")
            record = {
                "conversationId": conversation_id,
                "workspacePaths": ws if isinstance(ws, list) else [],
                "modelName": str(payload.get("modelName") or ""),
                "lastUserInput": str(payload.get("lastUserInput") or "")[:300],
                "hookEventName": ev or "SessionStart",
                "source": "session_start",
                "updatedMs": int(time.time() * 1000),
                "updatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            tmp = out_dir / f"new_session.{os.getpid()}.tmp"
            dst = out_dir / "new_session.json"
            tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, dst)
    except Exception:
        pass
    sys.stdout.write("{}\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
