import logging
import time
from pathlib import Path

from app.schemas import Snapshot

logger = logging.getLogger(__name__)

SNAPSHOT_MSG_PREFIX = "agentdesk:snap:"
MAX_SNAPSHOTS = 200


class SnapshotManager:
    def __init__(self, workspace_dir: Path, enable_git_snapshots: bool = False) -> None:
        self.workspace_dir = workspace_dir
        self.enable_git_snapshots = enable_git_snapshots
        self._snapshots: list[Snapshot] = []

    def create_snapshot(self, label: str) -> Snapshot:
        snapshot_hash = self._try_git_snapshot(label)
        snapshot = Snapshot(
            id=snapshot_hash or f"snap_{int(time.time())}",
            hash=snapshot_hash,
            label=label,
            timestamp="now",
            state="done",
        )
        self._snapshots.append(snapshot)
        if len(self._snapshots) > MAX_SNAPSHOTS:
            self._snapshots = self._snapshots[-MAX_SNAPSHOTS:]
        return snapshot

    def list_snapshots(self) -> list[Snapshot]:
        return self._snapshots

    def rollback(self, snapshot_id: str) -> bool:
        target = next(
            (s for s in self._snapshots if s.id == snapshot_id or s.hash == snapshot_id),
            None,
        )
        if target is None:
            return False

        if not self.enable_git_snapshots or not target.hash:
            logger.warning("rollback_skipped_no_git", extra={"snapshot_id": snapshot_id})
            return False

        try:
            from git import Repo

            repo = Repo(self.workspace_dir, search_parent_directories=True)
            repo.git.reset("--hard", target.hash)
            logger.info("rollback_ok", extra={"snapshot_id": snapshot_id, "hash": target.hash})
            return True
        except Exception:
            logger.exception("rollback_failed", extra={"snapshot_id": snapshot_id})
            return False

    def _try_git_snapshot(self, label: str) -> str | None:
        if not self.enable_git_snapshots:
            return None

        try:
            from git import Repo

            repo = Repo(self.workspace_dir, search_parent_directories=True)
            repo.git.add(A=True)
            commit = repo.index.commit(f"{SNAPSHOT_MSG_PREFIX}{label}:{int(time.time())}")
            return commit.hexsha[:12]
        except Exception:
            return None
