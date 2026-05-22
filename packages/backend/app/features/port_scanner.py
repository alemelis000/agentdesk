"""
Async dev-server port scanner.
Scans common localhost ports and returns responding HTTP servers with
framework hints extracted from response headers and body.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Optional
import httpx

COMMON_DEV_PORTS = [
    3000, 3001, 3002, 3003,
    4000, 4173, 4174,
    5000, 5001, 5173, 5174,
    8000, 8001, 8080, 8081, 8088, 8888,
    9000, 9001,
]

FRAMEWORK_HINTS = {
    "__NEXT_DATA__": "Next.js",
    "/_next/": "Next.js",
    "vite": "Vite",
    "__vite": "Vite",
    "nuxt": "Nuxt",
    "__nuxt": "Nuxt",
    "svelte": "SvelteKit",
    "__sveltekit": "SvelteKit",
    "remix": "Remix",
    "__remixContext": "Remix",
    "astro": "Astro",
    "angular": "Angular",
    "vue": "Vue",
    "react": "React",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "rails": "Rails",
    "laravel": "Laravel",
    "express": "Express",
}


@dataclass
class DetectedServer:
    port: int
    url: str
    title: Optional[str] = None
    framework: Optional[str] = None
    status_code: int = 200
    content_type: str = "text/html"
    headers: dict = field(default_factory=dict)


class PortScanner:
    def __init__(self, host: str = "localhost", timeout: float = 0.8):
        self.host = host
        self.timeout = timeout
        self._last_scan: list[DetectedServer] = []
        self._primary: Optional[DetectedServer] = None

    async def scan(self) -> list[DetectedServer]:
        """Scan all common dev ports concurrently. Returns list of responding servers."""
        tasks = [self._probe(port) for port in COMMON_DEV_PORTS]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        servers = [r for r in results if isinstance(r, DetectedServer)]
        # Sort: lower ports first (3000 is usually the primary dev server)
        servers.sort(key=lambda s: s.port)
        self._last_scan = servers
        self._primary = servers[0] if servers else None
        return servers

    async def _probe(self, port: int) -> DetectedServer:
        """Probe a single port. Raises on failure (caught by gather)."""
        url = f"http://{self.host}:{port}"
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(url)
        ct = resp.headers.get("content-type", "")
        if not (resp.status_code < 400 and ("text/html" in ct or "application/json" in ct or ct == "")):
            raise ValueError(f"Port {port}: not a dev server ({resp.status_code} {ct})")

        body = resp.text[:4000]  # Only read the first 4KB for detection
        framework = _detect_framework(body, dict(resp.headers))
        title = _extract_title(body)
        return DetectedServer(
            port=port,
            url=url,
            title=title,
            framework=framework,
            status_code=resp.status_code,
            content_type=ct,
            headers=dict(resp.headers),
        )

    @property
    def primary(self) -> Optional[DetectedServer]:
        return self._primary

    @property
    def all_servers(self) -> list[DetectedServer]:
        return self._last_scan

    def get_primary_url(self) -> Optional[str]:
        return self._primary.url if self._primary else None


def _detect_framework(body: str, headers: dict) -> Optional[str]:
    body_lower = body.lower()
    server_header = headers.get("server", "").lower()
    # Check body hints
    for hint, name in FRAMEWORK_HINTS.items():
        if hint.lower() in body_lower or hint.lower() in server_header:
            return name
    return None


def _extract_title(body: str) -> Optional[str]:
    import re
    m = re.search(r"<title[^>]*>([^<]{1,120})</title>", body, re.IGNORECASE)
    return m.group(1).strip() if m else None
