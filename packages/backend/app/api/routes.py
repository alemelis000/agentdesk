import asyncio
import random
from datetime import UTC, datetime
from typing import cast

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from playwright.async_api import Error as PlaywrightError

from app.schemas import (
    BrowserActionRequest,
    ExecuteCommandRequest,
    ExecuteCommandResponse,
    GuardrailEvent,
    GuardrailResponseRequest,
    ReadFileRequest,
    ScreenshotRequest,
    ToggleMockingRequest,
    WriteFileRequest,
)
from app.services import AppServices
from app.ws.events import event_bus

router = APIRouter()


def services(request: Request) -> AppServices:
    return cast(AppServices, request.app.state.services)


def browser_url(payload_url: str, app_services: AppServices) -> str:
    target_url = payload_url or app_services.sandbox.get_session().target_url
    if not target_url:
        raise HTTPException(status_code=400, detail="No target app URL configured. Start AgentDesk with --target-url or --target-cmd.")
    return target_url


@router.get("/v1/auth/status")
async def auth_status(request: Request):
    """Returns whether API key auth is configured."""
    settings = request.app.state.settings
    return {
        "auth_enabled": bool(settings.api_key),
        "note": "Set AGENTDESK_API_KEY env var to enable auth" if not settings.api_key else "Auth active",
    }


@router.get("/health")
async def health(request: Request) -> dict:
    app_services = services(request)
    return {
        "ok": True,
        "service": "agentdesk-backend",
        "session_id": app_services.sandbox.get_session().id,
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.get("/v1/sandbox")
async def get_sandbox(request: Request):
    return services(request).sandbox.get_session()

@router.get("/v1/sandbox/mode")
async def get_sandbox_mode(request: Request):
    sandbox = services(request).sandbox
    mode = "docker" if hasattr(sandbox, "_container_id") else ("host" if sandbox.allow_host_subprocess else "demo")
    docker_available = getattr(sandbox, "_docker_available", False)
    return {"mode": mode, "docker_available": docker_available}


@router.get("/v1/files/tree")
async def get_file_tree(request: Request, max_depth: int = Query(default=10, ge=1, le=20)):
    return {"files": services(request).filesystem.tree(max_depth=max_depth)}


@router.post("/v1/files/read")
async def read_file(payload: ReadFileRequest, request: Request):
    app_services = services(request)
    protected_reason = app_services.guardrails.check_file_access(payload.path, write=False)
    if protected_reason:
        app_services.audit.record("guardrail_blocked", {"path": payload.path, "reason": protected_reason, "source": "http"})
        raise HTTPException(status_code=403, detail=protected_reason)
    content = await app_services.filesystem.read_text(payload.path)
    app_services.audit.record("file_read", {"path": payload.path, "source": "http"})
    return {"success": True, "path": payload.path, "content": content}


@router.post("/v1/files/write")
async def write_file(payload: WriteFileRequest, request: Request):
    app_services = services(request)
    protected_reason = app_services.guardrails.check_file_access(payload.path, write=True)
    if protected_reason:
        app_services.audit.record("guardrail_blocked", {"path": payload.path, "reason": protected_reason, "source": "http"})
        raise HTTPException(status_code=403, detail=protected_reason)
    app_services.snapshots.create_snapshot(f"before write {payload.path}")
    bytes_written = await app_services.filesystem.write_text(payload.path, payload.content)
    tree = await app_services.filesystem.tree_async()
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "FILE_CHANGED", "path": payload.path, "content": payload.content})
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "FILE_TREE", "files": [node.model_dump() for node in tree]})
    app_services.audit.record("file_written", {"path": payload.path, "bytes": bytes_written, "source": "http"})
    return {"success": True, "path": payload.path, "bytes": bytes_written, "tree": tree}


@router.get("/v1/resources")
async def get_resources(request: Request):
    resources = services(request).resources.current()
    return resources


@router.get("/v1/snapshots")
async def list_snapshots(request: Request):
    return {"snapshots": services(request).snapshots.list_snapshots()}


@router.post("/v1/snapshots/{snapshot_id}/rollback")
async def rollback_snapshot(snapshot_id: str, request: Request):
    app_services = services(request)
    if not app_services.snapshots.rollback(snapshot_id):
        raise HTTPException(status_code=404, detail="Snapshot not found")
    tree = await app_services.filesystem.tree_async()
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "FILE_TREE", "files": [node.model_dump() for node in tree]})
    return {"success": True, "hash": snapshot_id}


@router.post("/v1/commands")
async def execute_command(payload: ExecuteCommandRequest, request: Request) -> ExecuteCommandResponse:
    app_services = services(request)
    session_id = app_services.sandbox.get_session().id
    guardrail = app_services.guardrails.check(payload.command)
    if guardrail.blocked:
        app_services.audit.record("guardrail_blocked", {"command": payload.command, "reason": guardrail.reason, "source": "http"})
        event = GuardrailEvent(id="guardrail_command", command=payload.command, reason=guardrail.reason, policy=guardrail.policy_source)
        approved = await event_bus.request_guardrail_approval(
            session_id,
            {"type": "GUARDRAIL_BLOCKED", "event": event.model_dump()},
        )
        if not approved:
            return ExecuteCommandResponse(stdout="", stderr=guardrail.reason, exit_code=126, duration_ms=0)

    snapshot = app_services.snapshots.create_snapshot(f"before command {payload.command[:40]}")
    try:
        response = await app_services.sandbox.execute(payload.command, timeout=payload.timeout, workdir=payload.workdir)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    response.snapshot_created = True
    response.snapshot_hash = snapshot.hash or snapshot.id
    await event_bus.emit(session_id, {"type": "SNAPSHOT", "snapshot": snapshot.model_dump()})
    if response.stdout:
        await event_bus.emit(session_id, {"type": "TERMINAL_OUTPUT", "data": response.stdout, "stream": "stdout"})
    if response.stderr:
        await event_bus.emit(session_id, {"type": "TERMINAL_OUTPUT", "data": response.stderr, "stream": "stderr"})
    app_services.audit.record(
        "command_executed",
        {"command": payload.command, "exit_code": response.exit_code, "duration_ms": response.duration_ms, "source": "http"},
    )
    return response


@router.post("/v1/guardrails/check")
async def check_guardrails(payload: ExecuteCommandRequest, request: Request):
    return services(request).guardrails.check(payload.command)


@router.post("/v1/guardrails/respond")
async def respond_guardrail(payload: GuardrailResponseRequest, request: Request):
    session_id = services(request).sandbox.get_session().id
    event_bus.resolve_guardrail(session_id, payload.allow)
    return {"allow": payload.allow}


@router.post("/v1/mocking")
async def toggle_mocking(payload: ToggleMockingRequest, request: Request):
    app_services = services(request)
    state = app_services.mocking.set_enabled(payload.enabled)
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "MOCKING", "enabled": state.enabled})
    return {"enabled": state.enabled, "domains": app_services.mocking.domains()}


@router.post("/v1/browser/screenshot")
async def browser_screenshot(payload: ScreenshotRequest, request: Request):
    app_services = services(request)
    try:
        preview = await app_services.browser.screenshot(browser_url(payload.url, app_services))
    except PlaywrightError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except (RuntimeError, OSError) as error:
        raise HTTPException(status_code=503, detail=f"Browser unavailable: {error}") from error
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "SCREENSHOT", "preview": preview.model_dump()})
    app_services.audit.record("browser_action", {"action": "screenshot", "url": preview.url, "source": "http"})
    return preview


@router.post("/v1/browser/action")
async def browser_action(payload: BrowserActionRequest, request: Request):
    app_services = services(request)
    try:
        preview = await app_services.browser.act(
            url=browser_url(payload.url, app_services),
            action=payload.action,
            selector=payload.selector,
            text=payload.text,
            key=payload.key,
            value=payload.value,
            x=payload.x,
            y=payload.y,
            scroll_y=payload.scroll_y,
            timeout_ms=payload.timeout_ms,
            full_page=payload.full_page,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except PlaywrightError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except (RuntimeError, OSError) as error:
        raise HTTPException(status_code=503, detail=f"Browser unavailable: {error}") from error
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "SCREENSHOT", "preview": preview.model_dump()})
    app_services.audit.record("browser_action", {"action": payload.action, "url": preview.url, "source": "http"})
    return preview


# Usage Stats Endpoint
@router.get("/v1/usage")
async def get_usage(request: Request):
    return services(request).usage.get_stats()


# Cloud Provisioning Simulation

async def simulate_cloud_provisioning(app):
    await asyncio.sleep(5)
    app.state.cloud_deployment = {
        "status": "ready",
        "url": f"https://cloud.agentdesk.dev/ws/cloud-{random.randint(1000, 9999)}"
    }

@router.get("/v1/cloud")
async def get_cloud_status(request: Request):
    if not hasattr(request.app.state, "cloud_deployment"):
        request.app.state.cloud_deployment = {"status": "idle", "url": None}
    return request.app.state.cloud_deployment

@router.post("/v1/cloud")
async def start_cloud_provisioning(request: Request, background_tasks: BackgroundTasks):
    request.app.state.cloud_deployment = {"status": "provisioning", "url": None}
    background_tasks.add_task(simulate_cloud_provisioning, request.app)
    return request.app.state.cloud_deployment


# Cost tracking
@router.get("/v1/costs")
async def get_costs(request: Request):
    return services(request).cost.get_stats()

@router.post("/v1/costs/reset")
async def reset_costs(request: Request):
    services(request).cost.reset()
    return {"ok": True}


# Recording
@router.post("/v1/recording/start")
async def start_recording(request: Request):
    services(request).recording.start()
    return services(request).recording.get_stats()

@router.post("/v1/recording/stop")
async def stop_recording(request: Request):
    services(request).recording.stop()
    return services(request).recording.get_stats()

@router.get("/v1/recording/status")
async def recording_status(request: Request):
    return services(request).recording.get_stats()

@router.get("/v1/recording/export.gif")
async def export_recording_gif(request: Request):
    from fastapi.responses import Response as FastAPIResponse
    try:
        gif_bytes = services(request).recording.export_gif(fps=2)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return FastAPIResponse(content=gif_bytes, media_type="image/gif",
                           headers={"Content-Disposition": "attachment; filename=agentdesk-session.gif"})


# Full-text search
@router.post("/v1/files/search")
async def search_files(payload: dict, request: Request):
    from app.features.search import search_workspace
    query = payload.get("query", "")
    if not query:
        raise HTTPException(status_code=400, detail="query is required")
    regex = bool(payload.get("regex", False))
    case_sensitive = bool(payload.get("case_sensitive", False))
    results = await search_workspace(
        services(request).filesystem.workspace_dir,
        query,
        regex=regex,
        case_sensitive=case_sensitive,
    )
    return {"results": results, "query": query}


# Snapshot diff
@router.get("/v1/snapshots/{snapshot_id}/diff")
async def snapshot_diff(snapshot_id: str, request: Request):
    app_services = services(request)
    try:
        from git import Repo
        repo = Repo(app_services.filesystem.workspace_dir, search_parent_directories=True)
        parent = f"{snapshot_id}^"
        diff_index = repo.commit(snapshot_id).diff(parent)
        files = []
        for diff_item in diff_index:
            try:
                before = repo.git.show(f"{parent}:{diff_item.a_path}") if diff_item.a_blob else ""
            except Exception:
                before = ""
            try:
                after = repo.git.show(f"{snapshot_id}:{diff_item.b_path}") if diff_item.b_blob else ""
            except Exception:
                after = ""
            files.append({"path": diff_item.b_path or diff_item.a_path, "before": before, "after": after})
        return {"snapshot_id": snapshot_id, "files": files}
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Diff not available: {e}") from e


# Templates
@router.get("/v1/templates")
async def list_templates(request: Request):
    from app.features.templates import TEMPLATES
    return {"templates": TEMPLATES}

@router.post("/v1/templates/{template_id}/apply")
async def apply_template(template_id: str, request: Request):
    from app.features.templates import apply_template as _apply
    app_services = services(request)
    try:
        written = await _apply(template_id, app_services.filesystem)
    except KeyError:
        raise HTTPException(status_code=404, detail="Template not found")
    tree = await app_services.filesystem.tree_async()
    session_id = app_services.sandbox.get_session().id
    from app.ws.events import event_bus as _bus
    await _bus.emit(session_id, {"type": "FILE_TREE", "files": [n.model_dump() for n in tree]})
    return {"ok": True, "files_written": written}


# AI & Service Mock routes (with cost tracking)
@router.post("/v1/mock/openai/chat/completions")
@router.post("/v1/mock/openai/v1/chat/completions")
async def mock_openai(request: Request):
    app_services = services(request)
    resp = app_services.mocking.get_openai_chat_completion()
    usage = resp.get("usage", {})
    call = app_services.cost.record("openai", resp.get("model", "gpt-4o-mini"),
                                    usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
    from app.ws.events import event_bus as _bus
    await _bus.emit(app_services.sandbox.get_session().id, {"type": "COST_UPDATE", "stats": app_services.cost.get_stats()})
    _ = call
    return resp

@router.post("/v1/mock/anthropic/v1/messages")
@router.post("/v1/mock/anthropic/messages")
async def mock_anthropic(request: Request):
    app_services = services(request)
    resp = app_services.mocking.get_anthropic_message()
    usage = resp.get("usage", {})
    call = app_services.cost.record("anthropic", resp.get("model", "claude-3-5-sonnet-20241022"),
                                    usage.get("input_tokens", 0), usage.get("output_tokens", 0))
    from app.ws.events import event_bus as _bus
    await _bus.emit(app_services.sandbox.get_session().id, {"type": "COST_UPDATE", "stats": app_services.cost.get_stats()})
    _ = call
    return resp

@router.api_route("/v1/mock/stripe/v1/{path:path}", methods=["GET", "POST", "DELETE"])
async def mock_stripe(path: str, request: Request):
    if "customer" in path:
        return services(request).mocking.get_stripe_customer()
    return services(request).mocking.get_stripe_charge()

@router.post("/v3/mail/send")
async def mock_sendgrid():
    return Response(status_code=202)

@router.post("/2010-04-01/Accounts/{account_sid}/Messages")
@router.post("/2010-04-01/Accounts/{account_sid}/Messages.json")
async def mock_twilio(account_sid: str, request: Request):
    return services(request).mocking.get_twilio_message()


# Network Inspector
@router.get("/v1/network/requests")
async def get_network_requests(request: Request):
    return {"requests": services(request).network_proxy.get_requests()}

@router.post("/v1/network/clear")
async def clear_network_requests(request: Request):
    services(request).network_proxy.clear()
    return {"ok": True}

@router.get("/v1/network/proxy-url")
async def get_proxy_url(request: Request):
    proxy = services(request).network_proxy
    return {"url": proxy.proxy_url if proxy.port else None, "port": proxy.port}


# ── /v1/mcp/execute — HTTP bridge for external agents ────────────────────────
#
# POST /v1/mcp/execute
# Body: {"tool": "<tool_name>", "arguments": {...}}
# Response: {"results": [{"type": "text", "text": "..."}, ...]}
#
# This allows agents that cannot use stdio MCP (e.g. Python scripts, n8n, REST
# clients) to call any AgentDesk MCP tool over plain HTTP.  The endpoint
# re-uses the same handlers as the MCP stdio server so the behaviour is
# identical; only the transport differs.
#
# Security note: this endpoint is only accessible on localhost (127.0.0.1) by
# default because the FastAPI server binds to localhost.  The caller must be
# running on the same machine.

@router.post("/v1/mcp/execute")
async def mcp_execute(payload: dict, request: Request):
    """Execute any AgentDesk MCP tool via HTTP.  Body: {tool, arguments}."""
    tool_name = payload.get("tool")
    arguments = payload.get("arguments") or {}

    if not tool_name:
        raise HTTPException(status_code=400, detail="'tool' field is required")

    # Import call_tool from the MCP server module and wire in the HTTP services
    from app.mcp_server import call_tool as _call_tool, _services as _mcp_services
    import app.mcp_server as _mcp_mod

    # Point the MCP module at the HTTP-server's already-initialised services
    # so we don't spin up a second browser / sandbox.
    app_services = services(request)
    _mcp_mod._services = app_services  # type: ignore[attr-defined]
    _mcp_mod._browser_started = True  # type: ignore[attr-defined]

    try:
        results = await _call_tool(tool_name, arguments)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # Serialise to a JSON-friendly list (images become base64 strings)
    out = []
    for r in results:
        if r.type == "text":
            out.append({"type": "text", "text": r.text})
        elif r.type == "image":
            out.append({"type": "image", "mimeType": r.mimeType, "data": r.data})

    return {"tool": tool_name, "results": out}


@router.get("/v1/mcp/tools")
async def list_mcp_tools(request: Request):
    """List all available AgentDesk MCP tools (name + description + schema)."""
    from app.mcp_server import list_tools as _list_tools
    tools = await _list_tools()
    return {
        "tools": [
            {"name": t.name, "description": t.description, "inputSchema": t.inputSchema}
            for t in tools
        ]
    }


# Mocking scenario control (REST convenience wrapper)
@router.get("/v1/mocking/scenario")
async def get_mocking_scenario(request: Request):
    return services(request).mocking.get_scenario_info()


@router.post("/v1/mocking/scenario")
async def set_mocking_scenario(payload: dict, request: Request):
    """Body: {"scenario": "success|error|empty|timeout|custom", "custom_bodies": {...}}"""
    scenario = payload.get("scenario", "success")
    custom_bodies = payload.get("custom_bodies") or {}
    app_services = services(request)
    try:
        import json as _json
        kwargs = {k: _json.dumps(v) if not isinstance(v, str) else v for k, v in custom_bodies.items()}
        state = app_services.mocking.set_scenario(scenario, **kwargs)
        await event_bus.emit(
            app_services.sandbox.get_session().id,
            {"type": "MOCKING_SCENARIO", "scenario": state.scenario, "enabled": state.enabled},
        )
        return {"scenario": state.scenario, "enabled": state.enabled}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ── Streaming command output (SSE) ────────────────────────────────────────────

@router.get("/v1/commands/stream")
async def stream_command(command: str, request: Request, timeout: int = 60, workdir: str | None = None):
    """
    Execute a shell command and stream output as Server-Sent Events.
    Each event: {"type": "stdout"|"stderr"|"done", "data": "..."}
    """
    from fastapi.responses import StreamingResponse
    import asyncio

    app_services = services(request)
    guardrail = app_services.guardrails.check(command)
    if guardrail.blocked:
        async def _blocked():
            yield f"data: {json.dumps({'type': 'error', 'data': f'Blocked: {guardrail.reason}'})}\n\n"
        return StreamingResponse(_blocked(), media_type="text/event-stream")

    async def _generate():
        try:
            import asyncio as _asyncio
            proc = await _asyncio.create_subprocess_shell(
                command,
                stdout=_asyncio.subprocess.PIPE,
                stderr=_asyncio.subprocess.STDOUT,
                cwd=str(app_services.filesystem.workspace_dir / workdir) if workdir else str(app_services.filesystem.workspace_dir),
            )
            assert proc.stdout is not None
            while True:
                try:
                    line = await _asyncio.wait_for(proc.stdout.readline(), timeout=timeout)
                except _asyncio.TimeoutError:
                    yield f"data: {json.dumps({'type': 'error', 'data': 'Command timed out'})}\n\n"
                    proc.kill()
                    break
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                yield f"data: {json.dumps({'type': 'stdout', 'data': text})}\n\n"
            await proc.wait()
            app_services.audit.record("command_stream", {"command": command, "exit_code": proc.returncode, "source": "sse"})
            yield f"data: {json.dumps({'type': 'done', 'exit_code': proc.returncode})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'data': str(exc)})}\n\n"

    return StreamingResponse(_generate(), media_type="text/event-stream",
                              headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Webhook receiver endpoints ────────────────────────────────────────────────

@router.post("/v1/webhooks/{name}")
async def receive_webhook(name: str, request: Request):
    """Accept an external webhook event and deliver it to waiting agents."""
    app_services = services(request)
    try:
        payload = await request.json()
    except Exception:
        payload = {"raw": await request.body().decode("utf-8", errors="replace")}
    headers = dict(request.headers)
    delivered = app_services.webhooks.deliver(name, payload=payload, headers=headers)
    app_services.webhooks.register(name)  # ensure registered
    app_services.audit.record("webhook_received", {"name": name, "source": "http"})
    return {"received": True, "name": name, "delivered": delivered}


@router.get("/v1/webhooks")
async def list_webhooks(request: Request):
    return {"webhooks": services(request).webhooks.list()}


@router.get("/v1/webhooks/{name}/history")
async def webhook_history(name: str, request: Request, limit: int = 20):
    return {"name": name, "events": services(request).webhooks.history(name, limit=limit)}


@router.delete("/v1/webhooks/{name}")
async def clear_webhook(name: str, request: Request):
    ok = services(request).webhooks.clear(name)
    return {"cleared": ok}


# ── Cassette library endpoints ────────────────────────────────────────────────

@router.get("/v1/cassettes")
async def list_cassettes(request: Request, service: str | None = None):
    return {"cassettes": services(request).cassettes.list(service=service)}


@router.get("/v1/cassettes/stats")
async def cassette_stats(request: Request):
    return services(request).cassettes.stats()


@router.delete("/v1/cassettes/{cassette_id}")
async def delete_cassette(cassette_id: str, request: Request):
    ok = services(request).cassettes.delete(cassette_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Cassette not found")
    return {"deleted": True, "cassette_id": cassette_id}


@router.delete("/v1/cassettes")
async def clear_cassettes(request: Request, service: str | None = None):
    count = services(request).cassettes.clear(service=service)
    return {"deleted": count}


# ── Cassette-aware mock proxy routes ─────────────────────────────────────────
#
# These override / extend the existing static mock routes.
# Order matters: cassette check → static fixture fallback.
# When AGENTDESK_RECORD_MODE=true and no cassette exists, we proxy to the
# real API, save the response as a cassette, and return it.

async def _cassette_or_fixture(
    request: Request,
    service: str,
    static_response,  # callable() → dict
    real_url: str,
) -> dict:
    """Core cassette-check-then-fixture logic used by all mock proxy routes."""
    from app.config import get_settings as _gs
    settings = _gs()
    app_services = services(request)
    cassette_store = app_services.cassettes

    try:
        body_bytes = await request.body()
    except Exception:
        body_bytes = b""

    # 1. Check cassette replay
    if settings.effective_cassette_mode:
        cassette = cassette_store.find(request.method, real_url, body_bytes)
        if cassette:
            return cassette["response_body"]

    # 2. Record mode: proxy to real API, save cassette
    if settings.record_mode or os.environ.get("AGENTDESK_RECORD_MODE", "").lower() in {"1", "true", "yes"}:
        headers = {k: v for k, v in request.headers.items() if k.lower() not in {"host", "content-length"}}
        try:
            result = await cassette_store.proxy_and_record(
                method=request.method,
                url=real_url,
                headers=headers,
                body=body_bytes or None,
            )
            return result["body"]
        except Exception:
            pass  # Fall through to static fixture

    # 3. Static fixture fallback
    return static_response()


@router.post("/v1/mock/openai/chat/completions")
@router.post("/v1/mock/openai/v1/chat/completions")
async def mock_openai_cassette(request: Request):
    app_services = services(request)
    resp = await _cassette_or_fixture(
        request, "openai",
        app_services.mocking.get_openai_chat_completion,
        "https://api.openai.com/v1/chat/completions",
    )
    usage = resp.get("usage", {}) if isinstance(resp, dict) else {}
    app_services.cost.record("openai", (resp or {}).get("model", "gpt-4o-mini"),
                             usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "COST_UPDATE", "stats": app_services.cost.get_stats()})
    return resp


@router.post("/v1/mock/anthropic/v1/messages")
@router.post("/v1/mock/anthropic/messages")
async def mock_anthropic_cassette(request: Request):
    app_services = services(request)
    resp = await _cassette_or_fixture(
        request, "anthropic",
        app_services.mocking.get_anthropic_message,
        "https://api.anthropic.com/v1/messages",
    )
    usage = resp.get("usage", {}) if isinstance(resp, dict) else {}
    app_services.cost.record("anthropic", (resp or {}).get("model", "claude-3-5-sonnet-20241022"),
                             usage.get("input_tokens", 0), usage.get("output_tokens", 0))
    await event_bus.emit(app_services.sandbox.get_session().id, {"type": "COST_UPDATE", "stats": app_services.cost.get_stats()})
    return resp


# ── Session report & memory viewer API ───────────────────────────────────────

@router.get("/v1/reports")
async def list_reports(request: Request):
    """List available session reports."""
    app_services = services(request)
    sessions_dir = app_services.filesystem.workspace_dir / ".agentdesk" / "sessions"
    reports = []
    if sessions_dir.exists():
        for session_dir in sorted(sessions_dir.iterdir(), reverse=True):
            report_html = session_dir / "report.html"
            report_json = session_dir / "report.json"
            if report_html.exists() or report_json.exists():
                meta = {}
                if (session_dir / "meta.json").exists():
                    try:
                        import json as _json
                        meta = _json.loads((session_dir / "meta.json").read_text())
                    except Exception:
                        pass
                reports.append({
                    "session_id": session_dir.name,
                    "has_html": report_html.exists(),
                    "has_json": report_json.exists(),
                    "started_at": meta.get("started_at", ""),
                    "report_url": f"/v1/reports/{session_dir.name}/html",
                })
    return {"reports": reports}


@router.get("/v1/reports/{session_id}/html")
async def get_report_html(session_id: str, request: Request):
    """Serve the HTML report for a session."""
    from fastapi.responses import HTMLResponse
    app_services = services(request)
    report_path = app_services.filesystem.workspace_dir / ".agentdesk" / "sessions" / session_id / "report.html"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Report not found. Call generate_report first.")
    return HTMLResponse(content=report_path.read_text(encoding="utf-8"))


@router.get("/v1/reports/{session_id}/json")
async def get_report_json(session_id: str, request: Request):
    """Return the JSON summary for a session."""
    app_services = services(request)
    report_path = app_services.filesystem.workspace_dir / ".agentdesk" / "sessions" / session_id / "report.json"
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Report not found. Call generate_report first.")
    import json as _json
    return _json.loads(report_path.read_text(encoding="utf-8"))


@router.post("/v1/reports/{session_id}/generate")
async def generate_session_report(session_id: str, request: Request):
    """Generate report.html + report.json for a session on demand."""
    from app.features.session_report import generate as _gen
    app_services = services(request)
    session_dir = app_services.filesystem.workspace_dir / ".agentdesk" / "sessions" / session_id
    if not session_dir.exists():
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    summary = _gen(session_dir=session_dir, workspace_dir=app_services.filesystem.workspace_dir)
    return {"session_id": session_id, "summary": summary, "report_url": f"/v1/reports/{session_id}/html"}


@router.get("/v1/memory")
async def get_memory(request: Request, prefix: str = ""):
    """List all agent memory entries."""
    return {"memory": services(request).memory.list(prefix=prefix)}


@router.put("/v1/memory/{key}")
async def set_memory(key: str, payload: dict, request: Request):
    """Set a memory entry. Body: {"value": ..., "ttl": N}"""
    app_services = services(request)
    value = payload.get("value")
    ttl = payload.get("ttl")
    app_services.memory.set(key, value, ttl=ttl)
    return {"key": key, "set": True}


@router.delete("/v1/memory/{key}")
async def delete_memory(key: str, request: Request):
    deleted = services(request).memory.delete(key)
    return {"key": key, "deleted": deleted}


@router.delete("/v1/memory")
async def clear_memory(request: Request, prefix: str = ""):
    count = services(request).memory.clear(prefix=prefix)
    return {"deleted": count}


# ── Dev server detection ──────────────────────────────────────────────────────
@router.get("/v1/devserver")
async def get_devserver(request: Request):
    svc: AppServices = request.app.state.services
    primary = svc.port_scanner.primary
    if not primary:
        # Trigger a scan
        servers = await svc.port_scanner.scan()
        primary = servers[0] if servers else None
    if not primary:
        return {"detected": False, "primary": None, "all": []}
    return {
        "detected": True,
        "primary": {
            "port": primary.port,
            "url": primary.url,
            "framework": primary.framework,
            "title": primary.title,
        },
        "all": [
            {"port": s.port, "url": s.url, "framework": s.framework, "title": s.title}
            for s in svc.port_scanner.all_servers
        ],
    }

@router.post("/v1/devserver/scan")
async def scan_devserver(request: Request):
    svc: AppServices = request.app.state.services
    servers = await svc.port_scanner.scan()
    return {
        "detected": len(servers) > 0,
        "servers": [
            {"port": s.port, "url": s.url, "framework": s.framework, "title": s.title}
            for s in servers
        ],
    }

# ── Project context ────────────────────────────────────────────────────────────
@router.get("/v1/context")
async def get_context(request: Request, reindex: bool = False):
    svc: AppServices = request.app.state.services
    if reindex or not svc.context._data.get("codebase"):
        await svc.context.index_codebase()
    return svc.context.get_full_context()

@router.post("/v1/context/goal")
async def set_context_goal(request: Request):
    body = await request.json()
    svc: AppServices = request.app.state.services
    goal = body.get("goal", "")
    context = body.get("context", "")
    svc.context.set_goal(goal, context)
    return {"ok": True, "goal": goal}

@router.post("/v1/context/notes")
async def add_context_note(request: Request):
    body = await request.json()
    svc: AppServices = request.app.state.services
    note = body.get("note", "")
    category = body.get("category", "general")
    svc.context.add_note(note, category)
    return {"ok": True, "note": note}

@router.delete("/v1/context/notes")
async def clear_context_notes(request: Request):
    svc: AppServices = request.app.state.services
    svc.context.clear_notes()
    return {"ok": True}

@router.get("/v1/context/changelog")
async def get_context_changelog(request: Request, limit: int = 20):
    svc: AppServices = request.app.state.services
    return {"changelog": svc.context.get_changelog(limit)}


# ── Custom mock HTTP endpoints (served by mock_api_manager MCP tool) ──────────

@router.api_route(
    "/v1/mock/custom/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def serve_custom_mock_endpoint(path: str, request: Request):
    """Serve a custom mock HTTP endpoint registered via the mock_api_manager MCP tool."""
    svc: AppServices = request.app.state.services
    endpoint = svc.mocking.resolve_endpoint(request.method, f"/{path}")
    if endpoint is None:
        raise HTTPException(
            status_code=404,
            detail=f"No mock endpoint registered for {request.method} /{path}. "
                   f"Use mock_api_manager action=add to create one.",
        )
    if endpoint.delay_ms > 0:
        await asyncio.sleep(endpoint.delay_ms / 1000.0)
    import json as _json
    return Response(
        content=_json.dumps(endpoint.body),
        status_code=endpoint.status,
        media_type="application/json",
        headers={"X-AgentDesk-Mock": "custom"},
    )
