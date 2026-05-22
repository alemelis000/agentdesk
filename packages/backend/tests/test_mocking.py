from __future__ import annotations

"""Unit tests for MockingEngine and SCENARIOS — no server required."""

import pytest

from app.features.mocking import MockingEngine, SCENARIOS


# ---------------------------------------------------------------------------
# Scenarios definition
# ---------------------------------------------------------------------------

def test_scenarios_defined():
    """SCENARIOS dict contains exactly the 5 expected keys."""
    assert set(SCENARIOS.keys()) == {"success", "error", "empty", "timeout", "custom"}


# ---------------------------------------------------------------------------
# Default state
# ---------------------------------------------------------------------------

def test_default_disabled():
    """A freshly-created MockingEngine is disabled with scenario='success'."""
    engine = MockingEngine()
    assert engine.state.enabled is False
    assert engine.state.scenario == "success"


# ---------------------------------------------------------------------------
# Enable / disable
# ---------------------------------------------------------------------------

def test_enable_disable():
    """set_enabled toggles the enabled flag and returns the state."""
    engine = MockingEngine()

    state = engine.set_enabled(True)
    assert state.enabled is True

    state = engine.set_enabled(False)
    assert state.enabled is False


# ---------------------------------------------------------------------------
# resolve() — disabled returns None
# ---------------------------------------------------------------------------

def test_resolve_returns_none_when_disabled():
    """resolve() returns None when the engine is disabled."""
    engine = MockingEngine()
    result = engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert result is None


# ---------------------------------------------------------------------------
# Scenario: success
# ---------------------------------------------------------------------------

def test_set_scenario_success():
    """resolve() returns a 200 fixture body when enabled + scenario=success."""
    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("success")

    result = engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert result is not None
    assert result["status"] == 200
    assert "choices" in result["body"]


# ---------------------------------------------------------------------------
# Scenario: error
# ---------------------------------------------------------------------------

def test_set_scenario_error():
    """resolve() returns a 4xx/5xx status when scenario=error."""
    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("error")

    result = engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert result is not None
    assert result["status"] >= 400


def test_set_scenario_error_stripe():
    """Stripe error scenario returns card_declined error."""
    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("error")

    result = engine.resolve("api.stripe.com", "/v1/charges", "POST")
    assert result is not None
    assert result["status"] == 402


# ---------------------------------------------------------------------------
# Scenario: empty
# ---------------------------------------------------------------------------

def test_set_scenario_empty():
    """resolve() with scenario=empty returns empty list/object bodies."""
    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("empty")

    result = engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert result is not None
    assert result["status"] == 200
    assert result["body"]["choices"] == []


# ---------------------------------------------------------------------------
# Scenario: timeout
# ---------------------------------------------------------------------------

def test_set_scenario_timeout():
    """resolve() with scenario=timeout returns body == '__timeout__'."""
    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("timeout")

    result = engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert result is not None
    assert result["body"] == "__timeout__"


# ---------------------------------------------------------------------------
# Scenario: custom
# ---------------------------------------------------------------------------

def test_set_scenario_custom():
    """set_scenario('custom', openai='...') causes resolve() to return the custom body."""
    import json

    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("custom", openai=json.dumps({"choices": []}))

    result = engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert result is not None
    assert result["status"] == 200
    assert result["body"] == {"choices": []}


# ---------------------------------------------------------------------------
# Invalid scenario
# ---------------------------------------------------------------------------

def test_invalid_scenario():
    """set_scenario() raises ValueError for an unknown scenario name."""
    engine = MockingEngine()
    with pytest.raises(ValueError, match="Unknown scenario"):
        engine.set_scenario("nonexistent_scenario")


# ---------------------------------------------------------------------------
# Call counts
# ---------------------------------------------------------------------------

def test_call_counts():
    """call_counts is incremented each time resolve() matches a domain."""
    engine = MockingEngine()
    engine.set_enabled(True)
    engine.set_scenario("success")

    assert engine.state.call_counts.get("openai", 0) == 0
    engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert engine.state.call_counts.get("openai", 0) == 1
    engine.resolve("api.openai.com", "/v1/chat/completions", "POST")
    assert engine.state.call_counts.get("openai", 0) == 2


# ---------------------------------------------------------------------------
# GitHub fixture
# ---------------------------------------------------------------------------

def test_github_response():
    """get_github_response('/repos/foo/bar/issues') returns a non-empty list."""
    engine = MockingEngine()
    result = engine.get_github_response("/repos/foo/bar/issues")
    assert isinstance(result, list)
    assert len(result) > 0
    assert result[0]["state"] == "open"


# ---------------------------------------------------------------------------
# Slack fixture
# ---------------------------------------------------------------------------

def test_slack_response():
    """get_slack_response('/chat.postMessage') returns ok=True."""
    engine = MockingEngine()
    result = engine.get_slack_response("/chat.postMessage")
    assert result["ok"] is True
    assert "ts" in result
