"""Lightweight HTTP logging proxy.

Starts a local aiohttp-based forward proxy on a free port. Subprocesses should
have HTTP_PROXY / HTTPS_PROXY set to its address so every outbound request is
captured and forwarded transparently.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from aiohttp import web


@dataclass
class NetworkRequest:
    method: str
    url: str
    status: int | None = None
    request_size: int = 0
    response_size: int = 0
    duration_ms: int = 0
    timestamp: float = field(default_factory=time.time)


class NetworkProxy:
    def __init__(self, max_entries: int = 500) -> None:
        self._requests: deque[NetworkRequest] = deque(maxlen=max_entries)
        self._port: int = 0
        self._runner: "web.AppRunner | None" = None
        self._on_request: asyncio.Queue[NetworkRequest] | None = None

    @property
    def port(self) -> int:
        return self._port

    @property
    def proxy_url(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    def get_requests(self) -> list[dict]:
        return [
            {
                "method": r.method,
                "url": r.url,
                "status": r.status,
                "request_size": r.request_size,
                "response_size": r.response_size,
                "duration_ms": r.duration_ms,
                "timestamp": r.timestamp,
            }
            for r in self._requests
        ]

    def clear(self) -> None:
        self._requests.clear()

    async def start(self) -> None:
        try:
            from aiohttp import web, ClientSession, ClientTimeout
        except ImportError:
            logger.warning("aiohttp not available — network proxy disabled")
            return

        proxy = self

        async def handle_connect(request: web.Request) -> web.Response:
            return web.Response(status=200, text="OK")

        async def handle_proxy(request: web.Request) -> web.StreamResponse:
            started = time.perf_counter()
            url = str(request.url)
            body = await request.read()
            entry = NetworkRequest(method=request.method, url=url, request_size=len(body))
            try:
                async with ClientSession(timeout=ClientTimeout(total=30)) as session:
                    async with session.request(
                        request.method,
                        url,
                        headers={k: v for k, v in request.headers.items() if k.lower() not in ("host", "transfer-encoding")},
                        data=body or None,
                        allow_redirects=True,
                    ) as upstream:
                        resp_body = await upstream.read()
                        entry.status = upstream.status
                        entry.response_size = len(resp_body)
                        entry.duration_ms = int((time.perf_counter() - started) * 1000)
                        proxy._requests.append(entry)
                        if proxy._on_request:
                            await proxy._on_request.put(entry)
                        return web.Response(
                            status=upstream.status,
                            headers={k: v for k, v in upstream.headers.items() if k.lower() not in ("transfer-encoding", "content-encoding")},
                            body=resp_body,
                        )
            except Exception as e:
                entry.status = 502
                entry.duration_ms = int((time.perf_counter() - started) * 1000)
                proxy._requests.append(entry)
                return web.Response(status=502, text=str(e))

        app = web.Application()
        app.router.add_route("CONNECT", "/{path:.*}", handle_connect)
        app.router.add_route("*", "/{path:.*}", handle_proxy)

        runner = web.AppRunner(app)
        await runner.setup()
        # Bind to a random free port
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self._port = site._server.sockets[0].getsockname()[1]  # type: ignore[union-attr]
        self._runner = runner
        logger.info("network_proxy_started", extra={"port": self._port})

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
            self._runner = None
