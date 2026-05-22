import hashlib
import json
import logging
import os
import time
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

WEEK_SECONDS = 7 * 24 * 3600
CAP_SECONDS = 5 * 3600  # 5 hours


def _machine_salt() -> str:
    """Return a stable per-machine secret that is NOT in the source code."""
    try:
        return str(uuid.getnode())
    except Exception:
        return "agentdesk-fallback-salt"

class UsageTracker:
    def __init__(self, workspace_dir: Path) -> None:
        self.workspace_dir = workspace_dir
        self.usage_file = workspace_dir / ".agentdesk" / "usage.json"
        self.week_start = time.time()
        self.total_seconds = 0.0
        self.last_tick = time.time()
        self._load_usage()

    def _generate_hash(self, week_start: float, total_seconds: float) -> str:
        data = f"{week_start:.3f}:{total_seconds:.3f}:{_machine_salt()}"
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    def _load_usage(self) -> None:
        if not self.usage_file.exists():
            self._save_usage()
            return

        try:
            with self.usage_file.open("r", encoding="utf-8") as f:
                data = json.load(f)
            
            week_start = data.get("week_start", time.time())
            total_seconds = data.get("total_seconds", 0.0)
            expected_hash = data.get("hash", "")
            
            # Verify integrity
            computed_hash = self._generate_hash(week_start, total_seconds)
            if computed_hash != expected_hash:
                logger.warning("Usage file tampering detected! Enforcing usage cap penalty.")
                # Penalty: mark as fully consumed to block access
                self.week_start = week_start
                self.total_seconds = float(CAP_SECONDS)
                self._save_usage()
                return

            # Check for weekly rollover
            if time.time() - week_start >= WEEK_SECONDS:
                logger.info("Weekly usage limit period expired. Resetting counter.")
                self.week_start = time.time()
                self.total_seconds = 0.0
                self._save_usage()
            else:
                self.week_start = week_start
                self.total_seconds = total_seconds

        except Exception as e:
            logger.error(f"Error reading usage file: {e}. Enforcing penalty.")
            self.total_seconds = float(CAP_SECONDS)
            self._save_usage()

    def _save_usage(self) -> None:
        try:
            self.usage_file.parent.mkdir(parents=True, exist_ok=True)
            computed_hash = self._generate_hash(self.week_start, self.total_seconds)
            
            data = {
                "week_start": self.week_start,
                "total_seconds": self.total_seconds,
                "hash": computed_hash
            }
            
            with self.usage_file.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to write usage file: {e}")

    def tick(self) -> None:
        current_time = time.time()
        elapsed = current_time - self.last_tick
        self.last_tick = current_time

        if elapsed < 0 or elapsed > 60:
            elapsed = 1.0

        if current_time - self.week_start >= WEEK_SECONDS:
            self.week_start = current_time
            self.total_seconds = 0.0
        else:
            self.total_seconds = min(self.total_seconds + elapsed, float(CAP_SECONDS + 60))

    def flush(self) -> None:
        self._save_usage()

    def get_stats(self) -> dict:
        remaining = max(0.0, float(CAP_SECONDS) - self.total_seconds)
        reset_in = max(0.0, WEEK_SECONDS - (time.time() - self.week_start))
        
        return {
            "total_seconds": int(self.total_seconds),
            "hours_used": round(self.total_seconds / 3600.0, 2),
            "hours_remaining": round(remaining / 3600.0, 2),
            "cap_exceeded": self.total_seconds >= float(CAP_SECONDS),
            "week_start": self.week_start,
            "reset_in_seconds": int(reset_in),
            "limit_hours": 5.0
        }
