"""Append-only audit event log."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pipeline.util import now_iso


class AuditLog:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.events: list[dict[str, Any]] = []
        if path and path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            self.events = data.get("events", [])

    def append(self, actor: str, action: str, record_id: str | None = None, **extra):
        entry = {
            "seq": len(self.events),
            "ts": now_iso(),
            "actor": actor,
            "action": action,
            "record_id": record_id,
            **extra,
        }
        self.events.append(entry)
        return entry

    def try_mutate(self, seq: int, new_action: str) -> bool:
        """Return False — append-only refuses mutation."""
        return False

    def try_delete(self, seq: int) -> bool:
        """Return False — append-only refuses deletion."""
        return False

    def to_list(self) -> list[dict]:
        return list(self.events)
