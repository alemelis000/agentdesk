"""
Persistent key-value memory store for autonomous agents.

Survives across MCP sessions. Stored in .agentdesk/memory.json.
Supports optional TTL (time-to-live) per key and namespace prefixes.

Agents use this to remember state between sessions:
    memory.set("last_test_run", {"passed": 42, "failed": 3}, ttl=86400)
    memory.get("last_test_run")   # → {"passed": 42, "failed": 3}
    memory.list("test_")          # → all keys starting with "test_"
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class AgentMemory:
    def __init__(self, workspace_dir: Path) -> None:
        self._path = workspace_dir / ".agentdesk" / "memory.json"
        self._path.parent.mkdir(parents=True, exist_ok=True)

    # ── Internal store ─────────────────────────────────────────────────────────

    def _load(self) -> dict:
        if not self._path.exists():
            return {}
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, data: dict) -> None:
        self._path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

    def _purge_expired(self, data: dict) -> dict:
        now = time.time()
        return {k: v for k, v in data.items() if v.get("expires_at") is None or v["expires_at"] > now}

    # ── Public API ─────────────────────────────────────────────────────────────

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """Store a value. Optional ttl in seconds."""
        data = self._purge_expired(self._load())
        data[key] = {
            "value": value,
            "set_at": time.time(),
            "expires_at": (time.time() + ttl) if ttl else None,
        }
        self._save(data)

    def get(self, key: str) -> Any | None:
        """Retrieve a value. Returns None if missing or expired."""
        data = self._purge_expired(self._load())
        entry = data.get(key)
        if entry is None:
            return None
        return entry["value"]

    def delete(self, key: str) -> bool:
        """Delete a key. Returns True if the key existed."""
        data = self._purge_expired(self._load())
        if key not in data:
            return False
        del data[key]
        self._save(data)
        return True

    def list(self, prefix: str = "") -> dict[str, Any]:
        """List keys (optionally filtered by prefix) with their values and TTL info."""
        data = self._purge_expired(self._load())
        now = time.time()
        result = {}
        for k, v in data.items():
            if k.startswith(prefix):
                result[k] = {
                    "value": v["value"],
                    "set_at": v["set_at"],
                    "ttl_remaining": (
                        max(0, int(v["expires_at"] - now)) if v.get("expires_at") else None
                    ),
                }
        return result

    def clear(self, prefix: str = "") -> int:
        """Clear all keys (optionally matching a prefix). Returns number of keys deleted."""
        data = self._purge_expired(self._load())
        if prefix:
            before = len(data)
            data = {k: v for k, v in data.items() if not k.startswith(prefix)}
            self._save(data)
            return before - len(data)
        count = len(data)
        self._save({})
        return count

    def append(self, key: str, item: Any, max_length: int = 100) -> int:
        """Append to a list stored at key. Creates it if missing. Returns new length."""
        existing = self.get(key)
        if not isinstance(existing, list):
            existing = []
        existing.append(item)
        if len(existing) > max_length:
            existing = existing[-max_length:]
        self.set(key, existing)
        return len(existing)
