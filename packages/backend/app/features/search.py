import asyncio
import re
from pathlib import Path

from app.sandbox.filesystem import IGNORED_NAMES

MAX_RESULTS = 500
MAX_FILE_SIZE = 2_000_000  # 2 MB


async def search_workspace(
    workspace_dir: Path,
    query: str,
    regex: bool = False,
    case_sensitive: bool = False,
) -> list[dict]:
    return await asyncio.to_thread(_search_sync, workspace_dir, query, regex, case_sensitive)


def _search_sync(workspace_dir: Path, query: str, regex: bool, case_sensitive: bool) -> list[dict]:
    flags = 0 if case_sensitive else re.IGNORECASE
    if regex:
        try:
            pattern = re.compile(query, flags)
        except re.error as e:
            raise ValueError(f"Invalid regex: {e}") from e
    else:
        escaped = re.escape(query)
        pattern = re.compile(escaped, flags)

    results: list[dict] = []

    for path in _iter_text_files(workspace_dir):
        if len(results) >= MAX_RESULTS:
            break
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        relative = path.relative_to(workspace_dir).as_posix()
        virtual_path = f"/workspace/{relative}"

        for lineno, line in enumerate(text.splitlines(), start=1):
            if len(results) >= MAX_RESULTS:
                break
            match = pattern.search(line)
            if match:
                results.append({
                    "path": virtual_path,
                    "line": lineno,
                    "column": match.start() + 1,
                    "content": line.rstrip(),
                    "match_start": match.start(),
                    "match_end": match.end(),
                })

    return results


def _iter_text_files(directory: Path):
    for path in sorted(directory.rglob("*")):
        if path.is_file() and not any(part in IGNORED_NAMES for part in path.parts):
            if path.stat().st_size <= MAX_FILE_SIZE:
                yield path
