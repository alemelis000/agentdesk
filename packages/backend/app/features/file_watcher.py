import asyncio
import contextlib
from dataclasses import dataclass
from pathlib import Path

from app.sandbox.filesystem import IGNORED_NAMES, WorkspaceFilesystem
from app.ws.events import event_bus


@dataclass(frozen=True)
class FileFingerprint:
    mtime_ns: int
    size: int


class WorkspaceWatcher:
    def __init__(self, session_id: str, filesystem: WorkspaceFilesystem, interval: float = 1.0) -> None:
        self.session_id = session_id
        self.filesystem = filesystem
        self.interval = interval
        self._known: dict[str, FileFingerprint] = {}

    async def run(self) -> None:
        self._known = self._snapshot()
        while True:
            await asyncio.sleep(self.interval)
            current = self._snapshot()
            known_paths = set(self._known)
            current_paths = set(current)
            created_or_changed = [path for path, fingerprint in current.items() if self._known.get(path) != fingerprint]
            deleted = known_paths - current_paths

            if created_or_changed or deleted:
                await event_bus.emit(
                    self.session_id,
                    {"type": "FILE_TREE", "files": [node.model_dump() for node in await self.filesystem.tree_async()]},
                )

            for virtual_path in created_or_changed:
                path = self.filesystem.resolve_path(virtual_path)
                if current[virtual_path].size > 1_000_000:
                    continue
                with contextlib.suppress(UnicodeDecodeError, OSError):
                    await event_bus.emit(
                        self.session_id,
                        {
                            "type": "FILE_CHANGED",
                            "path": virtual_path,
                            "content": path.read_text(encoding="utf-8"),
                            "op": "update" if virtual_path in self._known else "create",
                        },
                    )

            for virtual_path in deleted:
                await event_bus.emit(self.session_id, {"type": "FILE_CHANGED", "path": virtual_path, "content": "", "op": "delete"})

            self._known = current

    def _snapshot(self) -> dict[str, FileFingerprint]:
        snapshot: dict[str, FileFingerprint] = {}
        for path in self._iter_files(self.filesystem.workspace_dir):
            stat = path.stat()
            snapshot[self.filesystem.to_virtual_path(path)] = FileFingerprint(mtime_ns=stat.st_mtime_ns, size=stat.st_size)
        return snapshot

    def _iter_files(self, directory: Path):
        for path in directory.iterdir():
            if path.name in IGNORED_NAMES:
                continue
            if path.is_dir():
                yield from self._iter_files(path)
            elif path.is_file():
                yield path
