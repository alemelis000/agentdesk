"""
CassetteStore — VCR-style record & replay for API calls.

Records real HTTP responses to disk and replays them deterministically so
agents can run offline, cheaply, and without hitting rate limits.

Cassette files live at:
    .agentdesk/cassettes/{service}/{cassette_id}.json

Each file follows this schema:
    {
        "cassette_id":       "sha256[:12]",
        "service":           "openai",
        "method":            "POST",
        "url":               "https://api.openai.com/v1/chat/completions",
        "request_body":      {...} | null,
        "response_status":   200,
        "response_body":     {...},
        "response_headers":  {"content-type": "application/json"},
        "recorded_at":       "2024-01-01T00:00:00Z",
        "play_count":        0
    }
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# ── Service hostname map ──────────────────────────────────────────────────────

_HOST_TO_SERVICE: dict[str, str] = {
    "api.openai.com": "openai",
    "openai.com": "openai",
    "api.anthropic.com": "anthropic",
    "anthropic.com": "anthropic",
    "api.stripe.com": "stripe",
    "stripe.com": "stripe",
    "api.sendgrid.com": "sendgrid",
    "sendgrid.com": "sendgrid",
    "api.twilio.com": "twilio",
    "twilio.com": "twilio",
    "api.github.com": "github",
    "github.com": "github",
    "slack.com": "slack",
    "hooks.slack.com": "slack",
}


# ── Module-level helper ───────────────────────────────────────────────────────

def _infer_service(url: str) -> str:
    """Map a URL to a known service name, falling back to 'unknown'."""
    try:
        host = urlparse(url).hostname or ""
    except Exception:
        return "unknown"
    host = host.lower()
    # exact match
    if host in _HOST_TO_SERVICE:
        return _HOST_TO_SERVICE[host]
    # suffix match (handles sub-domains not in the table)
    for key, name in _HOST_TO_SERVICE.items():
        if host.endswith(f".{key}") or host == key:
            return name
    return "unknown"


# ── CassetteStore ─────────────────────────────────────────────────────────────

class CassetteStore:
    """Persist and retrieve HTTP cassettes for VCR-style replay."""

    def __init__(self, workspace_dir: Path) -> None:
        self._base: Path = workspace_dir / ".agentdesk" / "cassettes"

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _cassette_dir(self, service: str) -> Path:
        d = self._base / service
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _hash(self, method: str, url: str, body_bytes: bytes) -> str:
        digest = hashlib.sha256(
            (method.upper() + url + body_bytes.decode("utf-8", errors="replace"))
            .encode("utf-8")
        ).hexdigest()
        return digest[:12]

    # ── Public API ────────────────────────────────────────────────────────────

    def find(self, method: str, url: str, body: bytes | None = None) -> dict | None:
        """Look up a cassette by request signature.

        Increments play_count on the cassette file if found.
        Returns the full cassette dict or None.
        """
        body_bytes = body or b""
        cassette_id = self._hash(method, url, body_bytes)
        service = _infer_service(url)

        # Search in inferred service dir first, then all dirs
        search_dirs: list[Path] = []
        if self._base.exists():
            inferred_dir = self._base / service
            if inferred_dir.exists():
                search_dirs.append(inferred_dir)
            for d in sorted(self._base.iterdir()):
                if d.is_dir() and d != inferred_dir:
                    search_dirs.append(d)

        for service_dir in search_dirs:
            candidate = service_dir / f"{cassette_id}.json"
            if candidate.exists():
                try:
                    data: dict = json.loads(candidate.read_text(encoding="utf-8"))
                    data["play_count"] = data.get("play_count", 0) + 1
                    candidate.write_text(
                        json.dumps(data, indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                    return data
                except Exception:
                    logger.exception("cassette_read_error path=%s", candidate)
                    return None
        return None

    def save(
        self,
        service: str,
        method: str,
        url: str,
        body: bytes | None,
        response_status: int,
        response_body: dict,
        response_headers: dict,
    ) -> str:
        """Persist a cassette.  Returns the cassette_id (hash)."""
        body_bytes = body or b""
        cassette_id = self._hash(method, url, body_bytes)

        effective_service = service if service else _infer_service(url)
        service_dir = self._cassette_dir(effective_service)

        try:
            request_body: Any = json.loads(body_bytes.decode("utf-8")) if body_bytes else None
        except Exception:
            request_body = body_bytes.decode("utf-8", errors="replace")

        cassette: dict[str, Any] = {
            "cassette_id": cassette_id,
            "service": effective_service,
            "method": method.upper(),
            "url": url,
            "request_body": request_body,
            "response_status": response_status,
            "response_body": response_body,
            "response_headers": dict(response_headers),
            "recorded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "play_count": 0,
        }

        path = service_dir / f"{cassette_id}.json"
        path.write_text(json.dumps(cassette, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.debug("cassette_saved id=%s service=%s", cassette_id, effective_service)
        return cassette_id

    def _detect_service(self, url: str) -> str:
        """Map a URL hostname to a human-readable service name."""
        return _infer_service(url)

    def list(self, service: str | None = None) -> list[dict]:
        """Return metadata for all cassettes, optionally filtered by service.

        The returned dicts omit request_body and response_body to keep
        the payload small.
        """
        results: list[dict] = []
        if not self._base.exists():
            return results

        dirs: list[Path]
        if service:
            target = self._base / service
            dirs = [target] if target.is_dir() else []
        else:
            dirs = [d for d in sorted(self._base.iterdir()) if d.is_dir()]

        for d in dirs:
            for f in sorted(d.glob("*.json")):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    results.append({
                        "cassette_id": data.get("cassette_id"),
                        "service": data.get("service"),
                        "method": data.get("method"),
                        "url": data.get("url"),
                        "response_status": data.get("response_status"),
                        "recorded_at": data.get("recorded_at"),
                        "play_count": data.get("play_count", 0),
                    })
                except Exception:
                    logger.warning("cassette_list_skip path=%s", f)
        return results

    def delete(self, cassette_id: str) -> bool:
        """Delete a single cassette by ID. Returns True if deleted."""
        if not self._base.exists():
            return False
        for f in self._base.rglob("*.json"):
            if f.stem == cassette_id:
                try:
                    f.unlink()
                    logger.debug("cassette_deleted id=%s", cassette_id)
                    return True
                except Exception:
                    logger.exception("cassette_delete_error id=%s", cassette_id)
                    return False
        return False

    def clear(self, service: str | None = None) -> int:
        """Delete all cassettes (or all for a specific service).

        Returns the count of deleted files.
        """
        if not self._base.exists():
            return 0

        count = 0
        if service:
            target = self._base / service
            if not target.is_dir():
                return 0
            files = list(target.glob("*.json"))
        else:
            files = list(self._base.rglob("*.json"))

        for f in files:
            try:
                f.unlink()
                count += 1
            except Exception:
                logger.warning("cassette_clear_skip path=%s", f)

        logger.debug("cassette_clear count=%d service=%s", count, service)
        return count

    def stats(self) -> dict:
        """Return aggregate statistics about the cassette store."""
        by_service: dict[str, int] = {}
        total = 0

        if self._base.exists():
            for d in self._base.iterdir():
                if d.is_dir():
                    n = sum(1 for _ in d.glob("*.json"))
                    if n:
                        by_service[d.name] = n
                        total += n

        return {
            "total": total,
            "by_service": by_service,
            "cassettes_dir": str(self._base),
        }

    # ── Async proxy & record ──────────────────────────────────────────────────

    async def proxy_and_record(
        self,
        method: str,
        url: str,
        headers: dict,
        body: bytes | None,
        real_api_key: str | None = None,
    ) -> dict:
        """Forward a real HTTP request, save the cassette, return replay dict.

        The returned dict has:
            {
                "status":       int,
                "body":         dict,
                "headers":      dict,
                "cassette_id":  str,
                "recorded":     True
            }
        """
        import aiohttp  # already in requirements.txt

        outgoing_headers = dict(headers)

        # Strip or replace Authorization header
        auth_key = next(
            (k for k in outgoing_headers if k.lower() == "authorization"), None
        )
        if real_api_key:
            key = auth_key or "Authorization"
            outgoing_headers[key] = f"Bearer {real_api_key}"
        elif auth_key:
            del outgoing_headers[auth_key]

        async with aiohttp.ClientSession() as session:
            req_kwargs: dict[str, Any] = {
                "headers": outgoing_headers,
                "allow_redirects": True,
            }
            if body:
                req_kwargs["data"] = body

            async with session.request(method.upper(), url, **req_kwargs) as resp:
                resp_status = resp.status
                resp_headers = dict(resp.headers)
                content_type = resp.content_type or ""
                if "json" in content_type:
                    try:
                        resp_body: dict = await resp.json(content_type=None)
                    except Exception:
                        raw = await resp.text(errors="replace")
                        resp_body = {"_raw": raw}
                else:
                    raw = await resp.text(errors="replace")
                    resp_body = {"_raw": raw}

        service = _infer_service(url)
        cassette_id = self.save(
            service=service,
            method=method,
            url=url,
            body=body,
            response_status=resp_status,
            response_body=resp_body,
            response_headers=resp_headers,
        )

        return {
            "status": resp_status,
            "body": resp_body,
            "headers": resp_headers,
            "cassette_id": cassette_id,
            "recorded": True,
        }
