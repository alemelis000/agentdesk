"""
Safe 'computer use' arms for autonomous agents.

Provides bounded, auditable access to:
  - Clipboard  (read / write)
  - HTTP client (direct requests with domain policy)
  - Desktop notifications (one-way, agent → human operator)

Intentionally NOT included (too dangerous):
  - Raw OS-level mouse / keyboard control
  - Full-screen desktop capture
  - Access to the user's existing browser profile / cookies
  - System file paths outside the workspace
"""

from __future__ import annotations

import json
import platform
import subprocess
from dataclasses import dataclass, field
from urllib.parse import urlsplit


# ── Clipboard ─────────────────────────────────────────────────────────────────

def clipboard_read() -> str:
    """Read plain text from the system clipboard.

    Returns an empty string if the clipboard is unavailable or empty.
    """
    try:
        sys = platform.system()
        if sys == "Darwin":
            return subprocess.check_output(["pbpaste"], text=True)
        if sys == "Windows":
            return subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                text=True,
            ).strip()
        # Linux — try xclip then xsel
        for cmd in [
            ["xclip", "-selection", "clipboard", "-o"],
            ["xsel", "--clipboard", "--output"],
        ]:
            try:
                return subprocess.check_output(cmd, text=True)
            except FileNotFoundError:
                continue
        return ""
    except Exception:
        return ""


def clipboard_write(text: str) -> bool:
    """Write plain text to the system clipboard.

    Returns True on success, False if the clipboard is unavailable.
    Text is truncated to 64 KB for safety.
    """
    text = text[:65_536]
    try:
        sys = platform.system()
        if sys == "Darwin":
            subprocess.run(["pbcopy"], input=text.encode(), check=True)
            return True
        if sys == "Windows":
            # Use Set-Clipboard via stdin to avoid shell-injection in the text
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"],
                input=text.encode(),
                check=True,
            )
            return True
        for cmd in [
            ["xclip", "-selection", "clipboard"],
            ["xsel", "--clipboard", "--input"],
        ]:
            try:
                subprocess.run(cmd, input=text.encode(), check=True)
                return True
            except FileNotFoundError:
                continue
        return False
    except Exception:
        return False


# ── Desktop notifications ─────────────────────────────────────────────────────

def notify(title: str, message: str) -> bool:
    """Send a desktop notification to the human operator.

    Non-blocking (fire and forget). Returns True if the notification was
    dispatched, False if the platform support is unavailable.
    Title and message are truncated to 256 chars each.
    """
    title = title[:256]
    message = message[:256]
    try:
        sys = platform.system()
        if sys == "Darwin":
            safe_title = title.replace('"', '\\"')
            safe_msg = message.replace('"', '\\"')
            script = f'display notification "{safe_msg}" with title "{safe_title}"'
            subprocess.Popen(["osascript", "-e", script])
            return True
        if sys == "Windows":
            ps = (
                "Add-Type -AssemblyName System.Windows.Forms;"
                "$n=New-Object System.Windows.Forms.NotifyIcon;"
                "$n.Icon=[System.Drawing.SystemIcons]::Information;"
                "$n.Visible=$true;"
                f"$n.ShowBalloonTip(5000,'{title}','{message}','Info')"
            )
            subprocess.Popen(["powershell", "-NoProfile", "-Command", ps])
            return True
        # Linux
        subprocess.Popen(["notify-send", title, message])
        return True
    except Exception:
        return False


# ── HTTP client with domain policy ───────────────────────────────────────────

@dataclass
class HttpPolicy:
    """Controls which URLs the HTTP tool may reach.

    allowed_domains: if non-empty, only these domains are reachable.
    blocked_domains: these domains are always refused.
    max_response_bytes: response bodies larger than this are truncated.
    timeout_seconds: per-request timeout.
    allow_post: when False, only GET and HEAD are permitted.
    """
    allowed_domains: list[str] = field(default_factory=list)
    blocked_domains: list[str] = field(default_factory=list)
    max_response_bytes: int = 2 * 1024 * 1024   # 2 MB
    timeout_seconds: float = 30.0
    allow_post: bool = True

    def check(self, method: str, url: str) -> str | None:
        """Return an error message if the request should be refused, else None."""
        hostname = urlsplit(url).hostname or ""

        for blocked in self.blocked_domains:
            if blocked in hostname:
                return f"Domain blocked by policy: {hostname}"

        if self.allowed_domains:
            if not any(a in hostname for a in self.allowed_domains):
                return f"Domain not in allowlist: {hostname}"

        if not self.allow_post and method.upper() not in {"GET", "HEAD"}:
            return f"Method {method.upper()} not allowed by policy (allow_post=False)"

        return None


# Open policy: no restrictions (default for agent-configured calls)
OPEN_POLICY = HttpPolicy()

# Research policy: GET-only, no social or ad networks
RESEARCH_POLICY = HttpPolicy(
    allow_post=False,
    blocked_domains=["facebook.com", "twitter.com", "x.com", "doubleclick.net"],
)


async def http_request(
    method: str,
    url: str,
    headers: dict | None = None,
    body: dict | str | None = None,
    policy: HttpPolicy | None = None,
    timeout: float = 30.0,
) -> dict:
    """Make an HTTP request and return a structured response dict.

    Returns:
        {
            "success": bool,
            "status": int | None,
            "content_type": str,
            "body": str | dict | None,   # JSON auto-parsed
            "error": str | None,
        }
    """
    import aiohttp

    active_policy = policy or OPEN_POLICY
    policy_error = active_policy.check(method, url)
    if policy_error:
        return {"success": False, "error": policy_error, "status": None, "body": None}

    effective_timeout = min(timeout, active_policy.timeout_seconds)
    try:
        async with aiohttp.ClientSession() as session:
            kwargs: dict = {
                "headers": headers or {},
                "timeout": aiohttp.ClientTimeout(total=effective_timeout),
            }
            if body is not None:
                if isinstance(body, dict):
                    kwargs["json"] = body
                else:
                    kwargs["data"] = str(body)

            async with session.request(method.upper(), url, **kwargs) as resp:
                content_type = resp.headers.get("content-type", "")
                raw = await resp.read()
                if len(raw) > active_policy.max_response_bytes:
                    raw = raw[: active_policy.max_response_bytes]

                if "json" in content_type:
                    try:
                        parsed_body = json.loads(raw)
                    except Exception:
                        parsed_body = raw.decode("utf-8", errors="replace")
                else:
                    parsed_body = raw.decode("utf-8", errors="replace")

                return {
                    "success": resp.status < 400,
                    "status": resp.status,
                    "content_type": content_type,
                    "body": parsed_body,
                    "error": None,
                }
    except Exception as exc:
        return {"success": False, "error": str(exc), "status": None, "body": None}
