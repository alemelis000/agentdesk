"""Persistent observation log — cross-session visual memory.

Every browser interaction is appended to .agentdesk/observations.jsonl.
The agent can query past observations by URL, date range, or keyword.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_DOM_SUMMARY = 500


class ObservationLog:
    def __init__(self, workspace_dir: Path) -> None:
        self._log_path = workspace_dir / ".agentdesk" / "observations.jsonl"
        self._log_path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        url: str,
        action: str,
        dom_summary: str = "",
        console_errors: list[str] | None = None,
        error_stacks: list[str] | None = None,
        a11y_violations: list[dict] | None = None,
        changed_fraction: float | None = None,
        regression: bool | None = None,
        note: str = "",
    ) -> None:
        entry = {
            "ts": time.time(),
            "url": url,
            "action": action,
            "dom_summary": dom_summary[:MAX_DOM_SUMMARY],
            "console_errors": (console_errors or [])[:5],
            "error_stacks": (error_stacks or [])[:3],
            "a11y_violations": (a11y_violations or [])[:10],
            "regression": regression,
            "changed_fraction": changed_fraction,
            "note": note,
        }
        try:
            with self._log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logger.warning("observation_log_write_failed", extra={"error": str(e)})

    def query(
        self,
        url: str | None = None,
        keyword: str | None = None,
        only_errors: bool = False,
        only_regressions: bool = False,
        limit: int = 20,
    ) -> list[dict]:
        if not self._log_path.exists():
            return []

        results: list[dict] = []
        try:
            lines = self._log_path.read_text(encoding="utf-8").splitlines()
        except Exception:
            return []

        for line in reversed(lines):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except Exception:
                continue

            if url and url not in entry.get("url", ""):
                continue
            if keyword and keyword.lower() not in json.dumps(entry).lower():
                continue
            if only_errors and not (entry.get("console_errors") or entry.get("error_stacks")):
                continue
            if only_regressions and not entry.get("regression"):
                continue

            results.append(entry)
            if len(results) >= limit:
                break

        return results

    def clear(self) -> None:
        if self._log_path.exists():
            self._log_path.write_text("", encoding="utf-8")
