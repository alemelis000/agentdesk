import asyncio
import contextlib
import logging
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_BUFFER_MAXLEN = 500  # ring buffer size per-session


@dataclass
class SessionConnections:
    clients: set[WebSocket] = field(default_factory=set)
    # Keyed by guardrail request id so concurrent requests don't overwrite each other.
    approval_futures: dict[str, asyncio.Future[bool]] = field(default_factory=dict)


class EventBus:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionConnections] = defaultdict(SessionConnections)
        self._lock = asyncio.Lock()
        # Per-session ring buffer — stores recent events for log_stream MCP tool
        self._buffers: dict[str, deque[dict]] = defaultdict(lambda: deque(maxlen=_BUFFER_MAXLEN))

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._sessions[session_id].clients.add(websocket)

    async def disconnect(self, session_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._sessions[session_id].clients.discard(websocket)

    async def emit(self, session_id: str, event: dict[str, Any]) -> None:
        # Buffer every event for log_stream queries
        self._buffers[session_id].append({
            **event,
            "_ts": datetime.now(UTC).isoformat(),
        })
        connections = list(self._sessions[session_id].clients)
        for websocket in connections:
            with contextlib.suppress(RuntimeError):
                try:
                    await websocket.send_json(event)
                except Exception:
                    logger.exception("failed_to_send_ws_event", extra={"session_id": session_id, "event_type": event.get("type")})
                    await self.disconnect(session_id, websocket)

    async def request_guardrail_approval(
        self, session_id: str, event: dict[str, Any], request_id: str = "", timeout: int = 120
    ) -> bool:
        key = request_id or id(event).__str__()
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._sessions[session_id].approval_futures[key] = future
        # Include the request_id in the event so the frontend can echo it back.
        await self.emit(session_id, {**event, "request_id": key})
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._sessions[session_id].approval_futures.pop(key, None)

    def get_recent_events(
        self,
        session_id: str,
        event_type: str | None = None,
        pattern: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """Return the most recent buffered events for a session, newest last."""
        import re as _re
        buf = list(self._buffers.get(session_id, []))
        if event_type:
            buf = [e for e in buf if e.get("type") == event_type]
        if pattern:
            rx = _re.compile(pattern, _re.IGNORECASE)
            buf = [e for e in buf if rx.search(str(e))]
        return buf[-limit:]

    def resolve_guardrail(self, session_id: str, allow: bool, request_id: str = "") -> None:
        session = self._sessions.get(session_id)
        if session is None:
            return
        if request_id:
            future = session.approval_futures.get(request_id)
            if future and not future.done():
                future.set_result(allow)
        else:
            # Fallback: resolve the oldest pending future for backwards compatibility.
            for future in session.approval_futures.values():
                if not future.done():
                    future.set_result(allow)
                    break


event_bus = EventBus()
