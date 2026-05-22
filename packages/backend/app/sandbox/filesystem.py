import asyncio
from pathlib import Path

import aiofiles
from fastapi import HTTPException

from app.schemas import FileNode

IGNORED_NAMES = {
    ".git",
    "node_modules",
    "dist",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
}
PROTECTED_NAMES = {".env", ".env.local"}


class WorkspaceFilesystem:
    def __init__(self, workspace_dir: Path) -> None:
        self.workspace_dir = workspace_dir.resolve()

    def resolve_path(self, virtual_path: str) -> Path:
        relative = virtual_path.removeprefix("/workspace").lstrip("/\\")
        resolved = (self.workspace_dir / relative).resolve()
        if resolved != self.workspace_dir and self.workspace_dir not in resolved.parents:
            raise HTTPException(status_code=400, detail="Path escapes workspace")
        return resolved

    def to_virtual_path(self, path: Path) -> str:
        relative = path.resolve().relative_to(self.workspace_dir)
        normalized = relative.as_posix()
        return f"/workspace/{normalized}" if normalized else "/workspace"

    async def read_text(self, virtual_path: str) -> str:
        path = self.resolve_path(virtual_path)
        if not path.exists() or not path.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        async with aiofiles.open(path, encoding="utf-8") as file:
            return await file.read()

    async def write_text(self, virtual_path: str, content: str) -> int:
        path = self.resolve_path(virtual_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        async with aiofiles.open(path, "w", encoding="utf-8") as file:
            await file.write(content)
        return len(content.encode("utf-8"))

    async def delete(self, virtual_path: str) -> None:
        path = self.resolve_path(virtual_path)
        if not path.exists():
            return
        if path.is_dir():
            raise HTTPException(status_code=400, detail="Directory deletion is not supported yet")
        path.unlink()

    def tree(self, max_depth: int = 10) -> list[FileNode]:
        return self._children(self.workspace_dir, depth=0, max_depth=max_depth)

    async def tree_async(self, max_depth: int = 10) -> list[FileNode]:
        return await asyncio.to_thread(self.tree, max_depth)

    def _children(self, directory: Path, depth: int, max_depth: int) -> list[FileNode]:
        if depth > max_depth:
            return []

        nodes: list[FileNode] = []
        for path in sorted(directory.iterdir(), key=lambda item: (item.is_file(), item.name.lower())):
            if path.name in IGNORED_NAMES:
                continue
            if path.is_dir():
                nodes.append(
                    FileNode(
                        name=path.name,
                        path=self.to_virtual_path(path),
                        type="folder",
                        children=self._children(path, depth + 1, max_depth),
                    )
                )
            else:
                nodes.append(
                    FileNode(
                        name=path.name,
                        path=self.to_virtual_path(path),
                        type="file",
                        locked=path.name in PROTECTED_NAMES,
                    )
                )
        return nodes
