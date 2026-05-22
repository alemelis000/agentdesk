"""Auto-detect and probe the dev server URL for a project workspace."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Ordered list of common dev server ports to probe
_PROBE_PORTS = [3000, 5173, 4200, 8080, 8000, 4000, 3001, 5000, 5174, 8888]

# Common dev script names in package.json
_DEV_SCRIPTS = ["dev", "start", "serve", "develop"]


async def probe_url(url: str, timeout: float = 2.0) -> bool:
    """Return True if the URL responds with any HTTP status within timeout."""
    try:
        import aiohttp
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
            async with session.get(url, allow_redirects=True) as resp:
                return resp.status < 600
    except Exception:
        return False


async def find_live_port(base: str = "http://localhost") -> str | None:
    """Check common dev ports and return the first that responds."""
    results = await asyncio.gather(*[probe_url(f"{base}:{port}") for port in _PROBE_PORTS])
    for port, alive in zip(_PROBE_PORTS, results):
        if alive:
            return f"{base}:{port}"
    return None


def detect_dev_command(workspace_dir: Path) -> str | None:
    """Read package.json or pyproject.toml to find the dev start command."""
    # Node project
    pkg = workspace_dir / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {})
            for name in _DEV_SCRIPTS:
                if name in scripts:
                    return f"npm run {name}"
        except Exception:
            pass

    # Python project with uvicorn or FastAPI pattern
    for pyproj in [workspace_dir / "pyproject.toml", workspace_dir / "setup.py"]:
        if pyproj.exists():
            text = pyproj.read_text(encoding="utf-8", errors="ignore")
            if "uvicorn" in text or "fastapi" in text:
                return "uvicorn main:app --reload"
            if "flask" in text:
                return "flask run"

    # Django
    if (workspace_dir / "manage.py").exists():
        return "python manage.py runserver"

    return None


async def ensure_target_reachable(target_url: str, workspace_dir: Path) -> dict:
    """
    Check if target_url is live. If not, auto-detect a live port or suggest
    the dev command. Returns a status dict for the MCP tool response.
    """
    if await probe_url(target_url):
        return {"reachable": True, "url": target_url}

    # Try to find any live dev server port
    live = await find_live_port()
    if live:
        return {
            "reachable": False,
            "url": target_url,
            "suggestion": f"Target URL is not responding, but found a live server at {live}. "
                          f"Use that URL or reconfigure AgentDesk with --target-url={live}",
            "live_url": live,
        }

    # Suggest the dev command
    cmd = detect_dev_command(workspace_dir)
    if cmd:
        return {
            "reachable": False,
            "url": target_url,
            "suggestion": f"No dev server detected. Run: {cmd}",
            "dev_command": cmd,
        }

    return {
        "reachable": False,
        "url": target_url,
        "suggestion": "Target URL is not responding. Start your dev server and ensure it is on a standard port (3000, 5173, 8080…).",
    }
