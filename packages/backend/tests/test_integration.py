from __future__ import annotations

"""End-to-end integration tests for the AgentDesk FastAPI backend."""

from pathlib import Path

import pytest
import httpx


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_health_endpoint(app_client: httpx.AsyncClient):
    """GET /health returns ok=True."""
    response = await app_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["service"] == "agentdesk-backend"
    assert "session_id" in data


# ---------------------------------------------------------------------------
# File tree
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_file_tree(app_client: httpx.AsyncClient):
    """GET /v1/files/tree returns a list that includes our test files."""
    response = await app_client.get("/v1/files/tree")
    assert response.status_code == 200
    data = response.json()
    assert "files" in data
    assert isinstance(data["files"], list)
    # The tree should be non-empty (we seeded src/index.js, package.json, README.md)
    assert len(data["files"]) > 0


# ---------------------------------------------------------------------------
# Read file
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_read_file(app_client: httpx.AsyncClient):
    """POST /v1/files/read returns content of src/index.js."""
    response = await app_client.post(
        "/v1/files/read",
        json={"path": "/workspace/src/index.js"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "hello" in data["content"]


# ---------------------------------------------------------------------------
# Write then read
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_write_and_read_file(app_client: httpx.AsyncClient, tmp_workspace: Path):
    """Write a new file then read it back and verify contents match."""
    content = "export const answer = 42;\n"
    write_response = await app_client.post(
        "/v1/files/write",
        json={"path": "/workspace/src/answer.js", "content": content},
    )
    assert write_response.status_code == 200
    write_data = write_response.json()
    assert write_data["success"] is True
    assert write_data["bytes"] == len(content.encode())

    read_response = await app_client.post(
        "/v1/files/read",
        json={"path": "/workspace/src/answer.js"},
    )
    assert read_response.status_code == 200
    assert read_response.json()["content"] == content


# ---------------------------------------------------------------------------
# Mocking toggle
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_mocking_toggle(app_client: httpx.AsyncClient):
    """POST /v1/mocking toggles the mocking enabled state."""
    # Enable
    r1 = await app_client.post("/v1/mocking", json={"enabled": True})
    assert r1.status_code == 200
    assert r1.json()["enabled"] is True

    # Disable
    r2 = await app_client.post("/v1/mocking", json={"enabled": False})
    assert r2.status_code == 200
    assert r2.json()["enabled"] is False


# ---------------------------------------------------------------------------
# Mocking scenario
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_mocking_scenario(app_client: httpx.AsyncClient):
    """POST /v1/mocking/scenario switches the active scenario."""
    r = await app_client.post("/v1/mocking/scenario", json={"scenario": "error"})
    assert r.status_code == 200
    data = r.json()
    assert data["scenario"] == "error"

    # Switch back to success so we don't pollute later tests
    r2 = await app_client.post("/v1/mocking/scenario", json={"scenario": "success"})
    assert r2.status_code == 200
    assert r2.json()["scenario"] == "success"


# ---------------------------------------------------------------------------
# Cassette stats
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_cassette_stats(app_client: httpx.AsyncClient):
    """GET /v1/cassettes/stats returns a stats dict with expected keys."""
    response = await app_client.get("/v1/cassettes/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "by_service" in data
    assert "cassettes_dir" in data


# ---------------------------------------------------------------------------
# Memory CRUD round-trip
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_memory_set_get_delete(app_client: httpx.AsyncClient):
    """PUT/GET/DELETE /v1/memory/{key} round-trip."""
    key = "test_key_integration"

    # Set
    put_r = await app_client.put(
        f"/v1/memory/{key}",
        json={"value": {"score": 99}, "ttl": None},
    )
    assert put_r.status_code == 200
    assert put_r.json()["set"] is True

    # List — key should appear
    list_r = await app_client.get("/v1/memory", params={"prefix": "test_key"})
    assert list_r.status_code == 200
    mem = list_r.json()["memory"]
    assert key in mem
    assert mem[key]["value"] == {"score": 99}

    # Delete
    del_r = await app_client.delete(f"/v1/memory/{key}")
    assert del_r.status_code == 200
    assert del_r.json()["deleted"] is True

    # Confirm gone
    list_r2 = await app_client.get("/v1/memory", params={"prefix": "test_key"})
    assert list_r2.status_code == 200
    assert key not in list_r2.json()["memory"]


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_webhooks_register_and_deliver(app_client: httpx.AsyncClient):
    """POST /v1/webhooks/{name} delivers event; GET history shows it."""
    name = "ci_build"

    # Deliver an event (also auto-registers the webhook)
    post_r = await app_client.post(
        f"/v1/webhooks/{name}",
        json={"status": "success", "ref": "main"},
    )
    assert post_r.status_code == 200
    post_data = post_r.json()
    assert post_data["received"] is True
    assert post_data["name"] == name

    # History endpoint should contain the event
    hist_r = await app_client.get(f"/v1/webhooks/{name}/history")
    assert hist_r.status_code == 200
    events = hist_r.json()["events"]
    assert len(events) >= 1
    assert events[-1]["payload"]["status"] == "success"

    # List endpoint should show the webhook
    list_r = await app_client.get("/v1/webhooks")
    assert list_r.status_code == 200
    names = [w["name"] for w in list_r.json()["webhooks"]]
    assert name in names


# ---------------------------------------------------------------------------
# MCP tools list
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_mcp_tools_list(app_client: httpx.AsyncClient):
    """GET /v1/mcp/tools returns a non-empty list of tool descriptors."""
    response = await app_client.get("/v1/mcp/tools")
    assert response.status_code == 200
    data = response.json()
    assert "tools" in data
    tools = data["tools"]
    assert len(tools) > 0
    # Each tool should have name, description, inputSchema
    first = tools[0]
    assert "name" in first
    assert "description" in first
    assert "inputSchema" in first


# ---------------------------------------------------------------------------
# MCP execute — get_cost_stats
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_mcp_execute_get_cost_stats(app_client: httpx.AsyncClient):
    """POST /v1/mcp/execute with tool=get_cost_stats returns stats in results."""
    response = await app_client.post(
        "/v1/mcp/execute",
        json={"tool": "get_cost_stats", "arguments": {}},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["tool"] == "get_cost_stats"
    assert "results" in data
    assert len(data["results"]) > 0
    # The first result should be a text payload
    assert data["results"][0]["type"] == "text"


# ---------------------------------------------------------------------------
# Reports list
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_reports_list(app_client: httpx.AsyncClient):
    """GET /v1/reports returns a list (empty for a fresh session is fine)."""
    response = await app_client.get("/v1/reports")
    assert response.status_code == 200
    data = response.json()
    assert "reports" in data
    assert isinstance(data["reports"], list)
