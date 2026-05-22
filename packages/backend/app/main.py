import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse as StarletteJSONResponse

from app.api.routes import router
from app.config import get_settings
from app.features.agent_memory import AgentMemory
from app.features.audit import AuditLog
from app.features.cassettes import CassetteStore
from app.features.context_engine import ContextEngine
from app.features.cost import CostTracker
from app.features.file_watcher import WorkspaceWatcher
from app.features.flows import FlowManager
from app.features.goal_checker import GoalChecker
from app.features.session_manager import SessionManager
from app.features.guardrails import GuardrailsEngine
from app.features.mocking import MockingEngine
from app.features.network_proxy import NetworkProxy
from app.features.observations import ObservationLog
from app.features.port_scanner import PortScanner
from app.features.recording import RecordingSession
from app.features.resources import ResourceMonitor
from app.features.snapshots import SnapshotManager
from app.features.test_runner import TestRunner
from app.features.usage import UsageTracker
from app.features.visual_regression import VisualRegressionManager
from app.features.webhooks import WebhookReceiver
from app.sandbox.browser import BrowserController
from app.sandbox.filesystem import WorkspaceFilesystem
from app.sandbox.manager import SandboxManager
from app.services import AppServices
from app.ws.events import event_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)

# Paths that are always public (no auth required)
_AUTH_BYPASS = {"/health", "/", "/ws", "/ws/terminal", "/ws/pty"}
_AUTH_BYPASS_PREFIXES = ("/ws/", "/v1/webhooks/")  # webhooks must be public for external delivery


class ApiKeyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: StarletteRequest, call_next):
        api_key = app.state.settings.api_key if hasattr(app.state, "settings") else ""
        if not api_key:
            # Auth disabled — local mode, pass through
            return await call_next(request)
        path = request.url.path
        # Check bypass list
        if path in _AUTH_BYPASS or any(path.startswith(p) for p in _AUTH_BYPASS_PREFIXES):
            return await call_next(request)
        # Check Authorization header
        auth_header = request.headers.get("Authorization", "")
        if auth_header == f"Bearer {api_key}":
            return await call_next(request)
        return StarletteJSONResponse(
            status_code=401,
            content={"detail": "Unauthorized. Set Authorization: Bearer <AGENTDESK_API_KEY>"},
        )


async def usage_tick_loop(app: FastAPI) -> None:
    try:
        while True:
            await asyncio.sleep(5)
            services = getattr(app.state, "services", None)
            if services and hasattr(services, "usage"):
                services.usage.tick()
                # Persist to disk at most once every 30 seconds.
                if int(asyncio.get_running_loop().time()) % 6 == 0:
                    services.usage.flush()
    except asyncio.CancelledError:
        # Final flush so no time is lost on shutdown.
        services = getattr(app.state, "services", None)
        if services and hasattr(services, "usage"):
            services.usage.flush()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    workspace = settings.workspace_dir
    app.state.settings = settings
    mocking_engine = MockingEngine()

    # FREE_MODE: auto-enable mocking and cassette replay for zero-cost local dev
    if settings.effective_free_mode:
        mocking_engine.set_enabled(True)
        mocking_engine.set_scenario("success")
        logger.info("agentdesk_free_mode_active: mocking enabled, scenario=success, cassette_replay=on")

    if settings.sandbox_mode == "docker":
        from app.sandbox.docker_manager import DockerSandboxManager
        _sandbox: SandboxManager = DockerSandboxManager(
            session_id=settings.session_id,
            project_dir=workspace,
            allow_host_subprocess=True,
            target_url=settings.target_url,
        )
        asyncio.create_task(_sandbox.start_container())  # type: ignore[attr-defined]
    else:
        _sandbox = SandboxManager(
            session_id=settings.session_id,
            project_dir=workspace,
            allow_host_subprocess=settings.enable_host_subprocess,
            target_url=settings.target_url,
        )
    app.state.services = AppServices(
        sandbox=_sandbox,
        filesystem=WorkspaceFilesystem(workspace),
        guardrails=GuardrailsEngine(workspace),
        snapshots=SnapshotManager(workspace, enable_git_snapshots=settings.enable_git_snapshots),
        mocking=mocking_engine,
        resources=ResourceMonitor(),
        browser=BrowserController(localhost_host=settings.browser_localhost_host, mocking_engine=mocking_engine),
        audit=AuditLog(workspace, settings.audit_log_path),
        usage=UsageTracker(workspace),
        cost=CostTracker(),
        recording=RecordingSession(),
        network_proxy=NetworkProxy(),
        visual_regression=VisualRegressionManager(workspace),
        observations=ObservationLog(workspace),
        flows=FlowManager(workspace),
        session_manager=SessionManager(workspace, session_id=settings.session_id),
        memory=AgentMemory(workspace),
        goal_checker=GoalChecker(),
        cassettes=CassetteStore(workspace),
        test_runner=TestRunner(workspace),
        webhooks=WebhookReceiver(),
        port_scanner=PortScanner(),
        context=ContextEngine(workspace),
    )
    await app.state.services.browser.start()
    await app.state.services.network_proxy.start()
    watcher = WorkspaceWatcher(settings.session_id, app.state.services.filesystem)
    watcher_task = asyncio.create_task(watcher.run())
    usage_task = asyncio.create_task(usage_tick_loop(app))

    # Background port scan on startup
    async def _background_scan():
        await asyncio.sleep(2)  # wait for the app to be fully ready
        try:
            await app.state.services.port_scanner.scan()
            # If no target_url configured, use detected server
            if not settings.target_url:
                primary = app.state.services.port_scanner.primary
                if primary:
                    app.state.services.sandbox.get_session().target_url = primary.url
        except Exception:
            pass

    asyncio.create_task(_background_scan())

    logger.info("agentdesk_backend_started", extra={"workspace": str(workspace), "session_id": settings.session_id})
    try:
        yield
    finally:
        watcher_task.cancel()
        usage_task.cancel()
        await asyncio.gather(watcher_task, usage_task, return_exceptions=True)
        await app.state.services.browser.stop()
        await app.state.services.network_proxy.stop()
        if hasattr(app.state.services.sandbox, "stop_container"):
            await app.state.services.sandbox.stop_container()


app = FastAPI(title="AgentDesk Backend", version="0.1.0", lifespan=lifespan)
settings = get_settings()


@app.middleware("http")
async def check_usage_limit(request: Request, call_next):
    services = getattr(request.app.state, "services", None)
    if services and hasattr(services, "usage"):
        stats = services.usage.get_stats()
        if stats["cap_exceeded"]:
            path = request.url.path
            is_allowed = (
                path == "/health"
                or path == "/v1/usage"
                or path.startswith("/v1/cloud")
                or not (path.startswith("/v1/") or path == "/ws" or path.startswith("/ws/"))
            )
            if not is_allowed:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Weekly usage cap exceeded (5 hours). Upgrade to Cloud or wait for next week."},
                )

    response = await call_next(request)
    return response
app.add_middleware(ApiKeyMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.websocket("/ws")
async def sandbox_events(websocket: WebSocket) -> None:
    app_services: AppServices = websocket.app.state.services
    if app_services.usage.get_stats()["cap_exceeded"]:
        await websocket.accept()
        await websocket.send_json({"type": "ERROR", "message": "Weekly usage cap exceeded (5 hours). Upgrade to Cloud."})
        await websocket.close(code=1008)
        return

    session_id = app_services.sandbox.get_session().id
    await event_bus.connect(session_id, websocket)

    try:
        await websocket.send_json({"type": "STATUS", "status": app_services.sandbox.get_session().status})
        await websocket.send_json({"type": "FILE_TREE", "files": [node.model_dump() for node in await app_services.filesystem.tree_async()]})
        await websocket.send_json({"type": "RESOURCES", "resources": app_services.resources.current().model_dump()})

        while True:
            command = await websocket.receive_json()
            command_type = command.get("type")
            if command_type == "GUARDRAIL_RESPONSE":
                event_bus.resolve_guardrail(session_id, bool(command.get("allow")), request_id=command.get("request_id", ""))
            elif command_type == "TOGGLE_MOCKING":
                state = app_services.mocking.set_enabled(bool(command.get("enabled")))
                await event_bus.emit(session_id, {"type": "MOCKING", "enabled": state.enabled})
            elif command_type == "FILE_EDIT":
                path = command.get("path")
                content = command.get("content")
                if isinstance(path, str) and isinstance(content, str):
                    await app_services.filesystem.write_text(path, content)
                    await event_bus.emit(session_id, {"type": "FILE_CHANGED", "path": path, "content": content})
            elif command_type == "ROLLBACK_REQUEST":
                snapshot_hash = command.get("hash")
                if isinstance(snapshot_hash, str):
                    app_services.snapshots.rollback(snapshot_hash)
                    await event_bus.emit(session_id, {"type": "FILE_TREE", "files": [node.model_dump() for node in await app_services.filesystem.tree_async()]})
    except WebSocketDisconnect:
        await event_bus.disconnect(session_id, websocket)


@app.websocket("/ws/terminal/{session_id}")
async def terminal_stream(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    app_services: AppServices = websocket.app.state.services
    if app_services.usage.get_stats()["cap_exceeded"]:
        await websocket.send_text("\x1b[31mWeekly usage cap exceeded (5 hours). Upgrade to Cloud.\x1b[0m\r\n")
        await websocket.close(code=1008)
        return

    if session_id != app_services.sandbox.get_session().id:
        await websocket.send_text("\x1b[31mUnknown AgentDesk session.\x1b[0m\r\n")
        await websocket.close(code=1008)
        return

    current_dir = app_services.sandbox.project_dir

    def virtual_cwd(path: Path) -> str:
        relative = path.resolve().relative_to(app_services.sandbox.project_dir)
        return f"/workspace/{relative.as_posix()}" if relative.as_posix() != "." else "/workspace"

    def prompt() -> str:
        return f"\x1b[35m{virtual_cwd(current_dir)} $ \x1b[0m"

    await websocket.send_text("\x1b[90mConnected to AgentDesk workspace terminal.\x1b[0m\r\n")
    await websocket.send_text(f"\x1b[90mCommands run in {app_services.sandbox.get_session().project_dir}.\x1b[0m\r\n\r\n")
    await websocket.send_text(prompt())

    line_buffer = ""

    try:
        while True:
            data = await websocket.receive_text()
            for char in data:
                if char in {"\r", "\n"}:
                    command = line_buffer.strip()
                    line_buffer = ""
                    await websocket.send_text("\r\n")
                    if command:
                        guardrail = app_services.guardrails.check(command)
                        if guardrail.blocked:
                            await websocket.send_text(f"\x1b[31mBlocked: {guardrail.reason}\x1b[0m\r\n")
                        elif command == "pwd":
                            await websocket.send_text(f"{virtual_cwd(current_dir)}\r\n")
                        elif command == "cd":
                            current_dir = app_services.sandbox.project_dir
                        elif command.startswith("cd "):
                            destination = command[3:].strip().strip('"')
                            try:
                                current_dir = app_services.sandbox.resolve_workdir(str((current_dir / destination).resolve()))
                            except ValueError as error:
                                await websocket.send_text(f"\x1b[31m{error}\x1b[0m\r\n")
                        else:
                            async for chunk in app_services.sandbox.execute_stream(command, workdir=virtual_cwd(current_dir)):
                                await websocket.send_text(chunk.data)
                    await websocket.send_text(prompt())
                elif char in {"\b", "\x7f"}:
                    if line_buffer:
                        line_buffer = line_buffer[:-1]
                        await websocket.send_text("\b \b")
                elif char == "\x03":
                    line_buffer = ""
                    await websocket.send_text(f"^C\r\n{prompt()}")
                elif char.isprintable() or char == " ":
                    line_buffer += char
                    await websocket.send_text(char)
    except WebSocketDisconnect:
        return


@app.websocket("/ws/pty/{session_id}")
async def pty_terminal(websocket: WebSocket, session_id: str) -> None:
    """Real PTY terminal — supports interactive programs (vim, htop, etc.)."""
    await websocket.accept()
    app_services: AppServices = websocket.app.state.services

    if app_services.usage.get_stats()["cap_exceeded"]:
        await websocket.send_bytes(b"\x1b[31mWeekly usage cap exceeded.\x1b[0m\r\n")
        await websocket.close(code=1008)
        return

    if session_id != app_services.sandbox.get_session().id:
        await websocket.send_bytes(b"\x1b[31mUnknown AgentDesk session.\x1b[0m\r\n")
        await websocket.close(code=1008)
        return

    if not app_services.sandbox.allow_host_subprocess:
        await websocket.send_bytes(b"\x1b[33mHost subprocess disabled. Set AGENTDESK_ENABLE_HOST_SUBPROCESS=true.\x1b[0m\r\n")
        await websocket.close(code=1008)
        return

    import os, sys
    cwd = str(app_services.sandbox.project_dir)
    env = {**os.environ, **app_services.sandbox._mocking_env()}
    if app_services.network_proxy.port:
        proxy_url = app_services.network_proxy.proxy_url
        env["HTTP_PROXY"] = proxy_url
        env["HTTPS_PROXY"] = proxy_url

    try:
        if sys.platform == "win32":
            from winpty import PtyProcess
            shell = os.environ.get("COMSPEC", "cmd.exe")
            proc = PtyProcess.spawn([shell], cwd=cwd, env=env)

            async def _read_loop() -> None:
                loop = asyncio.get_running_loop()
                while True:
                    try:
                        data = await loop.run_in_executor(None, proc.read, 4096)
                        if not data:
                            break
                        await websocket.send_bytes(data.encode("utf-8", errors="replace"))
                    except Exception:
                        break

            read_task = asyncio.create_task(_read_loop())
            try:
                while True:
                    raw = await websocket.receive_bytes()
                    msg_str = raw.decode("utf-8", errors="replace")
                    if msg_str.startswith("\x1b[8;"):
                        # Resize: ESC[8;rows;colst
                        try:
                            _, rest = msg_str[4:].split(";", 1)
                            rows_s, cols_s = rest.rstrip("t").split(";")
                            proc.setwinsize(int(rows_s), int(cols_s))
                        except Exception:
                            pass
                    else:
                        proc.write(msg_str)
            except WebSocketDisconnect:
                pass
            finally:
                read_task.cancel()
                proc.terminate()
        else:
            import pty as _pty
            shell = os.environ.get("SHELL", "/bin/bash")
            master_fd, slave_fd = _pty.openpty()
            proc = await asyncio.create_subprocess_exec(
                shell,
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=cwd,
                env=env,
                close_fds=True,
            )
            os.close(slave_fd)

            loop = asyncio.get_running_loop()

            async def _read_loop() -> None:
                while True:
                    try:
                        data = await loop.run_in_executor(None, os.read, master_fd, 4096)
                        if not data:
                            break
                        await websocket.send_bytes(data)
                    except OSError:
                        break

            read_task = asyncio.create_task(_read_loop())
            try:
                while True:
                    raw = await websocket.receive_bytes()
                    if raw[:4] == b"\x1b[8;":
                        try:
                            import struct, termios, fcntl
                            rest = raw[4:].decode()
                            rows_s, cols_s = rest.rstrip("t").split(";")
                            winsize = struct.pack("HHHH", int(rows_s), int(cols_s), 0, 0)
                            fcntl.ioctl(master_fd, termios.TIOCSWINSZ, winsize)
                        except Exception:
                            pass
                    else:
                        os.write(master_fd, raw)
            except WebSocketDisconnect:
                pass
            finally:
                read_task.cancel()
                if proc.returncode is None:
                    proc.kill()
                os.close(master_fd)
    except Exception:
        logger.exception("pty_terminal_error")


# Serve static frontend files if they exist
frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

