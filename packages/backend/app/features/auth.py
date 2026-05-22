"""
AgentDesk HTTP API authentication helpers.

When AGENTDESK_API_KEY is set, the HTTP server requires:
    Authorization: Bearer <key>

The MCP stdio server (mcp_server.py) does NOT use HTTP auth —
it uses the stdio transport directly and is already process-isolated.

Webhook endpoints (/v1/webhooks/{name}) are intentionally public
so external services (GitHub, Stripe) can POST without setup.
"""
from __future__ import annotations

import secrets
from pathlib import Path


def generate_key(length: int = 32) -> str:
    """Generate a cryptographically secure random API key."""
    return secrets.token_urlsafe(length)


def save_key(key: str, workspace_dir: Path) -> Path:
    """Save an API key to .agentdesk/.api_key (chmod 600 on Unix)."""
    key_file = workspace_dir / ".agentdesk" / ".api_key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(key, encoding="utf-8")
    try:
        import stat
        key_file.chmod(stat.S_IRUSR | stat.S_IWUSR)  # 600
    except Exception:
        pass
    return key_file


def load_key(workspace_dir: Path) -> str | None:
    """Load the API key from .agentdesk/.api_key if it exists."""
    key_file = workspace_dir / ".agentdesk" / ".api_key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip() or None
    return None
