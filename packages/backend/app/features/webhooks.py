"""
WebhookReceiver — lets agents wait for external events without polling.

Usage:
  receiver.register("github_push")
  # → exposes POST /v1/webhooks/github_push

  event = await receiver.wait_for_event("github_push", timeout=60)
  # → blocks until event arrives or timeout

  # External system posts to /v1/webhooks/github_push → agent unblocks
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_HISTORY_MAX = 100
_WEBHOOK_PATH_PREFIX = "/v1/webhooks"


class WebhookReceiver:
    """Event-driven webhook receiver.

    Agents register named endpoints and suspend until an external system
    delivers a payload — no polling required.
    """

    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue] = {}
        self._history: dict[str, list[dict]] = defaultdict(list)
        self._registered: dict[str, str] = {}  # name → created_at ISO string

    # ── Internal helpers ───────────────────────────────────────────────────────

    def _ensure_registered(self, name: str) -> None:
        """Create queue / history slot for *name* if not already present."""
        if name not in self._registered:
            self.register(name)

    # ── Public API ─────────────────────────────────────────────────────────────

    def register(self, name: str) -> str:
        """Register a webhook name (idempotent).

        Returns the webhook path that external systems should POST to.
        """
        if name not in self._registered:
            self._registered[name] = datetime.now(timezone.utc).isoformat()
            self._queues.setdefault(name, asyncio.Queue())
            # defaultdict handles history automatically; touch it anyway so the
            # key is present even before any events arrive.
            _ = self._history[name]
            logger.debug("webhook_registered name=%s", name)
        return f"{_WEBHOOK_PATH_PREFIX}/{name}"

    async def wait_for_event(
        self, name: str, timeout: float = 30.0
    ) -> dict | None:
        """Wait for an event on the named webhook queue.

        Blocks until a payload is delivered or *timeout* seconds elapse.
        Returns the event dict, or None on timeout.
        Auto-registers *name* if it has not been registered yet.
        """
        self._ensure_registered(name)
        queue = self._queues[name]
        try:
            event: dict = await asyncio.wait_for(queue.get(), timeout=timeout)
            logger.debug("webhook_event_received name=%s", name)
            return event
        except asyncio.TimeoutError:
            logger.debug("webhook_wait_timeout name=%s timeout=%s", name, timeout)
            return None

    def deliver(
        self, name: str, payload: dict, headers: dict | None = None
    ) -> bool:
        """Deliver a payload to the named webhook queue.

        Builds a delivery record and saves it to history (capped at
        _HISTORY_MAX per name).  Returns True if the name is registered,
        False otherwise.
        """
        registered = name in self._registered
        record: dict = {
            "payload": payload,
            "headers": headers or {},
            "received_at": datetime.now(timezone.utc).isoformat(),
            "name": name,
        }

        # Always persist to history regardless of registration state so that
        # deliveries arriving slightly before register() are not silently lost.
        history = self._history[name]
        history.append(record)
        if len(history) > _HISTORY_MAX:
            del history[: len(history) - _HISTORY_MAX]

        if registered:
            self._queues[name].put_nowait(record)
            logger.debug("webhook_delivered name=%s", name)
        else:
            logger.warning("webhook_deliver_unknown name=%s", name)

        return registered

    def list(self) -> list[dict]:
        """Return a summary of all registered webhooks."""
        result: list[dict] = []
        for name, created_at in self._registered.items():
            result.append(
                {
                    "name": name,
                    "registered_at": created_at,
                    "pending": self._queues[name].qsize(),
                    "total_received": len(self._history[name]),
                }
            )
        return result

    def clear(self, name: str) -> bool:
        """Drain all pending events from the named queue.

        Returns True if the webhook existed, False otherwise.
        """
        if name not in self._registered:
            return False
        queue = self._queues[name]
        drained = 0
        while not queue.empty():
            try:
                queue.get_nowait()
                drained += 1
            except asyncio.QueueEmpty:
                break
        logger.debug("webhook_cleared name=%s drained=%d", name, drained)
        return True

    def history(self, name: str, limit: int = 20) -> list[dict]:
        """Return the last *limit* events received on this webhook.

        Returns an empty list if the name is unknown or no events have
        been delivered yet.
        """
        events = self._history.get(name, [])
        return events[-limit:]
