import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

_IGNORE = {".agentdesk", ".git", "node_modules", "__pycache__", ".pytest_cache", "dist", ".ruff_cache"}


def _copy_workspace(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name in _IGNORE:
            continue
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target, ignore=shutil.ignore_patterns(*_IGNORE), dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


class SessionManager:
    """
    Tracks a single agent run: tool-call counting, time limits,
    optional filesystem isolation, and named checkpoints.

    When isolated=True, the project workspace is copied to
    .agentdesk/sessions/{session_id}/workspace/ before any tool runs.
    All services that accept a workspace_dir should use effective_workspace.
    """

    def __init__(
        self,
        workspace_dir: Path,
        *,
        session_id: str | None = None,
        isolated: bool = False,
        max_tool_calls: int | None = None,
        max_duration_seconds: float | None = None,
    ) -> None:
        self.session_id = session_id or uuid.uuid4().hex[:8]
        self.isolated = isolated
        self.max_tool_calls = max_tool_calls
        self.max_duration_seconds = max_duration_seconds

        self._started_at = time.monotonic()
        self._started_wall = datetime.now(timezone.utc)
        self._tool_calls = 0

        sessions_root = workspace_dir / ".agentdesk" / "sessions"
        self.session_dir = sessions_root / self.session_id
        self.session_dir.mkdir(parents=True, exist_ok=True)

        if isolated:
            self.effective_workspace: Path = self.session_dir / "workspace"
            if not self.effective_workspace.exists():
                _copy_workspace(workspace_dir, self.effective_workspace)
        else:
            self.effective_workspace = workspace_dir

        (self.session_dir / "meta.json").write_text(json.dumps({
            "session_id": self.session_id,
            "started_at": self._started_wall.isoformat(),
            "isolated": isolated,
            "max_tool_calls": max_tool_calls,
            "max_duration_seconds": max_duration_seconds,
            "workspace": str(self.effective_workspace),
        }, indent=2))

    # ── Limits ────────────────────────────────────────────────────────────────

    def elapsed_seconds(self) -> float:
        return time.monotonic() - self._started_at

    def check_and_increment(self) -> None:
        """Check limits, then increment the counter. Raises RuntimeError if exceeded."""
        if self.max_tool_calls and self._tool_calls >= self.max_tool_calls:
            raise RuntimeError(
                f"Sandbox limit reached: max_tool_calls={self.max_tool_calls} exceeded."
            )
        if self.max_duration_seconds and self.elapsed_seconds() > self.max_duration_seconds:
            raise RuntimeError(
                f"Sandbox limit reached: max_duration={self.max_duration_seconds:.0f}s exceeded "
                f"after {self.elapsed_seconds():.0f}s."
            )
        self._tool_calls += 1

    # ── Checkpoints ──────────────────────────────────────────────────────────

    def checkpoint(self, name: str) -> dict:
        dest = self.session_dir / "checkpoints" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if self.isolated:
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(self.effective_workspace, dest)
        else:
            import subprocess
            r = subprocess.run(
                ["git", "stash", "create"],
                cwd=self.effective_workspace,
                capture_output=True,
                text=True,
            )
            ref = r.stdout.strip() or "clean"
            dest.mkdir(exist_ok=True)
            (dest / "git_ref.txt").write_text(ref)
        return {"checkpoint": name, "created_at": datetime.now(timezone.utc).isoformat()}

    def restore(self, name: str) -> dict:
        dest = self.session_dir / "checkpoints" / name
        if not dest.exists():
            raise ValueError(f"Checkpoint '{name}' not found")
        if self.isolated:
            shutil.rmtree(self.effective_workspace)
            shutil.copytree(dest, self.effective_workspace)
        else:
            import subprocess
            ref_file = dest / "git_ref.txt"
            ref = ref_file.read_text().strip() if ref_file.exists() else "clean"
            if ref and ref != "clean":
                subprocess.run(["git", "checkout", ref, "--", "."], cwd=self.effective_workspace, check=False)
            else:
                subprocess.run(["git", "checkout", "--", "."], cwd=self.effective_workspace, check=False)
        return {"checkpoint": name, "restored_at": datetime.now(timezone.utc).isoformat()}

    def list_checkpoints(self) -> list[str]:
        cp_dir = self.session_dir / "checkpoints"
        if not cp_dir.exists():
            return []
        return [p.name for p in sorted(cp_dir.iterdir()) if p.is_dir()]

    # ── Info ──────────────────────────────────────────────────────────────────

    def info(self) -> dict:
        return {
            "session_id": self.session_id,
            "started_at": self._started_wall.isoformat(),
            "elapsed_seconds": round(self.elapsed_seconds(), 1),
            "tool_calls": self._tool_calls,
            "max_tool_calls": self.max_tool_calls,
            "max_duration_seconds": self.max_duration_seconds,
            "isolated": self.isolated,
            "workspace": str(self.effective_workspace),
            "checkpoints": self.list_checkpoints(),
        }
