"""
MockingEngine — intercepts real API calls with local fixtures.

Zero cost, zero latency, fully offline. Supports named scenarios so agents
can test different app states without touching real endpoints.

Scenarios:
  success   → happy-path responses (default)
  error     → 4xx / 5xx responses for every endpoint
  empty     → empty lists, 204s, zero-result payloads
  timeout   → simulates network timeout (raises asyncio.TimeoutError)
  custom    → per-endpoint overrides provided via set_scenario()

Usage from MCP tool:
    mocking_engine.set_scenario("error")
    mocking_engine.set_scenario("custom", openai_chat='{"choices":[]}')
    mocking_engine.set_enabled(True)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

# ── Supported domains ─────────────────────────────────────────────────────────

MOCK_DOMAINS: dict[str, str] = {
    "api.openai.com": "OpenAI API responses",
    "api.anthropic.com": "Anthropic API responses",
    "api.stripe.com": "Stripe billing responses",
    "api.sendgrid.com": "SendGrid email responses",
    "api.twilio.com": "Twilio messaging responses",
    "api.github.com": "GitHub REST API responses",
    "slack.com": "Slack Web API responses",
}

SCENARIOS: dict[str, str] = {
    "success": "Happy-path 200 responses for all endpoints",
    "error": "4xx/5xx error responses (test error handling)",
    "empty": "Empty lists, zero results, 204 No Content",
    "timeout": "Simulated network timeout (raises TimeoutError in route handler)",
    "custom": "Per-endpoint overrides set via set_scenario(custom_bodies=…)",
}


# ── Custom HTTP endpoints ─────────────────────────────────────────────────────

@dataclass
class CustomEndpoint:
    method: str          # "GET", "POST", …
    path: str            # "/api/users"
    status: int          # 200
    body: Any            # JSON-serialisable
    delay_ms: int = 0    # simulated latency


# ── State ─────────────────────────────────────────────────────────────────────

@dataclass
class MockingState:
    enabled: bool = False
    scenario: str = "success"
    custom_overrides: dict[str, Any] = field(default_factory=dict)
    call_counts: dict[str, int] = field(default_factory=dict)
    activated_at: float | None = None

    def record_call(self, key: str) -> None:
        self.call_counts[key] = self.call_counts.get(key, 0) + 1


# ── Engine ────────────────────────────────────────────────────────────────────

class MockingEngine:
    def __init__(self) -> None:
        self.state = MockingState()
        self._custom_endpoints: dict[str, CustomEndpoint] = {}  # key = "METHOD:/path"

    # ── Custom endpoint CRUD ──────────────────────────────────────────────────

    def add_endpoint(self, method: str, path: str, status: int, body: Any, delay_ms: int = 0) -> str:
        """Register a custom mock HTTP endpoint. Returns the endpoint key."""
        if not path.startswith("/"):
            path = "/" + path
        key = f"{method.upper()}:{path}"
        self._custom_endpoints[key] = CustomEndpoint(method.upper(), path, status, body, delay_ms)
        return key

    def list_endpoints(self) -> list[dict]:
        return [
            {"key": k, "method": e.method, "path": e.path,
             "status": e.status, "body": e.body, "delay_ms": e.delay_ms}
            for k, e in self._custom_endpoints.items()
        ]

    def delete_endpoint(self, key: str) -> bool:
        return bool(self._custom_endpoints.pop(key, None))

    def clear_endpoints(self) -> int:
        n = len(self._custom_endpoints)
        self._custom_endpoints.clear()
        return n

    def resolve_endpoint(self, method: str, path: str) -> CustomEndpoint | None:
        return self._custom_endpoints.get(f"{method.upper()}:{path}")

    # ── Control ───────────────────────────────────────────────────────────────

    def set_enabled(self, enabled: bool) -> MockingState:
        self.state.enabled = enabled
        if enabled and self.state.activated_at is None:
            self.state.activated_at = time.time()
        elif not enabled:
            self.state.activated_at = None
        return self.state

    def set_scenario(self, scenario: str, **custom_bodies: str) -> MockingState:
        """Switch to a named scenario. For 'custom', pass keyword args as
        endpoint_key=json_string, e.g. openai_chat='{"choices":[]}'."""
        if scenario not in SCENARIOS:
            raise ValueError(f"Unknown scenario '{scenario}'. Choose from: {list(SCENARIOS)}")
        self.state.scenario = scenario
        if scenario == "custom" and custom_bodies:
            import json
            for k, v in custom_bodies.items():
                try:
                    self.state.custom_overrides[k] = json.loads(v)
                except Exception:
                    self.state.custom_overrides[k] = v
        elif scenario != "custom":
            self.state.custom_overrides.clear()
        return self.state

    def get_scenario_info(self) -> dict:
        return {
            "enabled": self.state.enabled,
            "scenario": self.state.scenario,
            "scenario_description": SCENARIOS.get(self.state.scenario, ""),
            "available_scenarios": SCENARIOS,
            "custom_overrides": list(self.state.custom_overrides.keys()),
            "call_counts": dict(self.state.call_counts),
            "activated_at": self.state.activated_at,
            "domains": MOCK_DOMAINS,
        }

    def domains(self) -> dict[str, str]:
        return MOCK_DOMAINS

    # ── Route resolution ──────────────────────────────────────────────────────

    def resolve(self, domain: str, path: str, method: str) -> dict | None:
        """Return a mock response dict for the given request, or None if not matched.

        Return schema:
            {"status": int, "body": dict | None, "headers": dict}
        Special value: body == "__timeout__" triggers timeout simulation.
        """
        if not self.state.enabled:
            return None

        s = self.state.scenario

        # Timeout scenario — caller should raise asyncio.TimeoutError
        if s == "timeout":
            return {"status": 0, "body": "__timeout__", "headers": {}}

        # Normalise domain (strip www / port)
        d = domain.split(":")[0].removeprefix("www.")

        # Custom overrides checked first
        if s == "custom":
            for key, body in self.state.custom_overrides.items():
                if key in d or key in path:
                    self.state.record_call(key)
                    return {"status": 200, "body": body, "headers": {"Content-Type": "application/json"}}

        # Route by domain / path
        if "openai.com" in d:
            return self._openai(path, method, s)
        if "anthropic.com" in d:
            return self._anthropic(path, method, s)
        if "stripe.com" in d:
            return self._stripe(path, method, s)
        if "sendgrid.com" in d:
            return self._sendgrid(path, method, s)
        if "twilio.com" in d:
            return self._twilio(path, method, s)
        if "github.com" in d:
            return self._github(path, method, s)
        if "slack.com" in d:
            return self._slack(path, method, s)

        return None

    # ── Per-service responses ─────────────────────────────────────────────────

    def _openai(self, path: str, method: str, scenario: str) -> dict:
        key = "openai"
        self.state.record_call(key)
        if scenario == "error":
            return _err(429, {"error": {"message": "Rate limit exceeded", "type": "requests", "code": "rate_limit_exceeded"}})
        if scenario == "empty":
            return _ok({"id": "chatcmpl-empty", "object": "chat.completion", "choices": [], "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})
        return _ok(self.get_openai_chat_completion())

    def _anthropic(self, path: str, method: str, scenario: str) -> dict:
        key = "anthropic"
        self.state.record_call(key)
        if scenario == "error":
            return _err(529, {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded (mocked)"}})
        if scenario == "empty":
            return _ok({"id": "msg_empty", "type": "message", "role": "assistant", "content": [], "model": "claude-3-5-sonnet-20241022", "stop_reason": "end_turn", "usage": {"input_tokens": 0, "output_tokens": 0}})
        return _ok(self.get_anthropic_message())

    def _stripe(self, path: str, method: str, scenario: str) -> dict:
        key = "stripe"
        self.state.record_call(key)
        if scenario == "error":
            return _err(402, {"error": {"type": "card_error", "code": "card_declined", "message": "Your card was declined (mocked)."}})
        if scenario == "empty":
            return _ok({"object": "list", "data": [], "has_more": False, "url": path})
        if "customers" in path:
            return _ok(self.get_stripe_customer())
        return _ok(self.get_stripe_charge())

    def _sendgrid(self, path: str, method: str, scenario: str) -> dict:
        key = "sendgrid"
        self.state.record_call(key)
        if scenario == "error":
            return _err(400, {"errors": [{"message": "The from address is invalid (mocked)", "field": "from"}]})
        if scenario == "empty":
            return {"status": 204, "body": None, "headers": {}}
        return {"status": 202, "body": None, "headers": {"X-Message-Id": "mock-msg-id-123"}}

    def _twilio(self, path: str, method: str, scenario: str) -> dict:
        key = "twilio"
        self.state.record_call(key)
        if scenario == "error":
            return _err(400, {"code": 21211, "message": "The 'To' number is not a valid phone number (mocked)", "status": 400})
        if scenario == "empty":
            return _ok({"messages": [], "meta": {"page": 0, "page_size": 20, "total": 0}})
        return _ok(self.get_twilio_message())

    def _github(self, path: str, method: str, scenario: str) -> dict:
        key = "github"
        self.state.record_call(key)
        if scenario == "error":
            return _err(403, {"message": "API rate limit exceeded (mocked)", "documentation_url": "https://docs.github.com/rest"})
        if scenario == "empty":
            return _ok([]) if path.rstrip("/").endswith("s") else _ok({})
        return _ok(self.get_github_response(path))

    def _slack(self, path: str, method: str, scenario: str) -> dict:
        key = "slack"
        self.state.record_call(key)
        if scenario == "error":
            return _ok({"ok": False, "error": "rate_limited"})
        if scenario == "empty":
            return _ok({"ok": True, "messages": [], "has_more": False})
        return _ok(self.get_slack_response(path))

    # ── Fixture helpers ───────────────────────────────────────────────────────

    def get_openai_chat_completion(self) -> dict:
        return {
            "id": "chatcmpl-mock123",
            "object": "chat.completion",
            "created": 1677652288,
            "model": "gpt-4o-mini",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "This is a mocked OpenAI response from AgentDesk. Mocking is active.",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 9, "completion_tokens": 12, "total_tokens": 21},
        }

    def get_anthropic_message(self) -> dict:
        return {
            "id": "msg_mock123",
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": "This is a mocked Anthropic response from AgentDesk. Mocking is active."}],
            "model": "claude-3-5-sonnet-20241022",
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 15},
        }

    def get_stripe_charge(self) -> dict:
        return {
            "id": "ch_mock123",
            "object": "charge",
            "amount": 100,
            "currency": "usd",
            "status": "succeeded",
            "paid": True,
            "captured": True,
            "refunded": False,
        }

    def get_stripe_customer(self) -> dict:
        return {
            "id": "cus_mock123",
            "object": "customer",
            "email": "customer@example.com",
            "name": "Jane Doe",
        }

    def get_twilio_message(self) -> dict:
        return {
            "sid": "SMmock123",
            "status": "queued",
            "body": "Mocked Twilio SMS sent from AgentDesk",
            "to": "+1234567890",
            "from": "+1987654321",
        }

    def get_github_response(self, path: str) -> dict:
        """Return a plausible GitHub API fixture based on path."""
        if "/repos/" in path and "/issues" in path:
            return [
                {
                    "id": 1,
                    "number": 42,
                    "title": "Mock issue from AgentDesk",
                    "state": "open",
                    "user": {"login": "mock-user"},
                    "created_at": "2024-01-01T00:00:00Z",
                    "body": "This is a mocked GitHub issue.",
                }
            ]
        if "/repos/" in path and "/pulls" in path:
            return [
                {
                    "id": 1,
                    "number": 7,
                    "title": "Mock pull request",
                    "state": "open",
                    "user": {"login": "mock-user"},
                    "head": {"ref": "feature/mock-branch"},
                    "base": {"ref": "main"},
                }
            ]
        if "/user" in path:
            return {"login": "mock-user", "id": 1, "name": "Mock User", "email": "mock@example.com"}
        return {"message": "Mocked GitHub response", "documentation_url": "https://docs.github.com/rest"}

    def get_slack_response(self, path: str) -> dict:
        """Return a plausible Slack Web API fixture."""
        if "chat.postMessage" in path:
            return {"ok": True, "channel": "C0123MOCK", "ts": "1234567890.123456", "message": {"type": "message", "text": "Mocked Slack message from AgentDesk"}}
        if "conversations.list" in path:
            return {
                "ok": True,
                "channels": [
                    {"id": "C0123MOCK", "name": "general", "is_channel": True, "num_members": 3},
                    {"id": "C0456MOCK", "name": "random", "is_channel": True, "num_members": 2},
                ],
            }
        if "users.list" in path:
            return {
                "ok": True,
                "members": [
                    {"id": "U0001MOCK", "name": "mock-user", "real_name": "Mock User", "is_bot": False},
                ],
            }
        return {"ok": True, "mocked": True}


# ── Response builders ─────────────────────────────────────────────────────────

def _ok(body: Any) -> dict:
    return {"status": 200, "body": body, "headers": {"Content-Type": "application/json"}}


def _err(status: int, body: Any) -> dict:
    return {"status": status, "body": body, "headers": {"Content-Type": "application/json"}}
