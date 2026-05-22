from __future__ import annotations

"""Shared pytest fixtures for AgentDesk backend tests."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import pytest_asyncio

from app.config import Settings


# ---------------------------------------------------------------------------
# tmp_workspace
# ---------------------------------------------------------------------------

@pytest.fixture()
def tmp_workspace(tmp_path: Path) -> Path:
    """Create a minimal project structure in a temp directory."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "index.js").write_text("console.log('hello')", encoding="utf-8")
    (tmp_path / "package.json").write_text(
        '{"name": "test-app", "version": "1.0.0"}', encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("# Test App", encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------------------
# test_settings
# ---------------------------------------------------------------------------

@pytest.fixture()
def test_settings(tmp_workspace: Path) -> Settings:
    """Return a Settings object pointing at the temporary workspace."""
    return Settings(
        project_dir=tmp_workspace,
        session_id="test_session",
        enable_host_subprocess=True,
        sandbox_mode="demo",
    )


# ---------------------------------------------------------------------------
# _build_services  (module-level helper, not a fixture)
# ---------------------------------------------------------------------------

def _build_services(workspace: Path):
    """Construct a real AppServices wired to *workspace*.

    BrowserController and NetworkProxy are replaced with mocks so no Playwright
    process is launched and no TCP port is bound.
    """
    from app.features.agent_memory import AgentMemory
    from app.features.audit import AuditLog
    from app.features.cassettes import CassetteStore
    from app.features.context_engine import ContextEngine
    from app.features.cost import CostTracker
    from app.features.flows import FlowManager
    from app.features.goal_checker import GoalChecker
    from app.features.guardrails import GuardrailsEngine
    from app.features.mocking import MockingEngine
    from app.features.network_proxy import NetworkProxy
    from app.features.observations import ObservationLog
    from app.features.port_scanner import PortScanner
    from app.features.recording import RecordingSession
    from app.features.resources import ResourceMonitor
    from app.features.session_manager import SessionManager
    from app.features.snapshots import SnapshotManager
    from app.features.test_runner import TestRunner
    from app.features.usage import UsageTracker
    from app.features.visual_regression import VisualRegressionManager
    from app.features.webhooks import WebhookReceiver
    from app.sandbox.browser import BrowserController
    from app.sandbox.filesystem import WorkspaceFilesystem
    from app.sandbox.manager import SandboxManager
    from app.services import AppServices

    mocking = MockingEngine()
    sandbox = SandboxManager(
        session_id="test_session",
        project_dir=workspace,
        allow_host_subprocess=False,
        target_url="",
    )

    # Stub the browser — avoids launching Playwright
    browser = MagicMock(spec=BrowserController)
    browser.start = AsyncMock(return_value=None)
    browser.stop = AsyncMock(return_value=None)
    browser.mocking_engine = mocking

    # Stub the network proxy — avoids binding a real TCP port
    proxy = MagicMock(spec=NetworkProxy)
    proxy.start = AsyncMock(return_value=None)
    proxy.stop = AsyncMock(return_value=None)
    proxy.port = 0
    proxy.proxy_url = None
    proxy.get_requests = MagicMock(return_value=[])
    proxy.clear = MagicMock()

    # Stub the port scanner — avoids real network probing in tests
    port_scanner = MagicMock(spec=PortScanner)
    port_scanner.scan = AsyncMock(return_value=[])
    port_scanner.primary = None
    port_scanner.get_primary_url = MagicMock(return_value=None)

    return AppServices(
        sandbox=sandbox,
        filesystem=WorkspaceFilesystem(workspace),
        guardrails=GuardrailsEngine(workspace),
        snapshots=SnapshotManager(workspace, enable_git_snapshots=False),
        mocking=mocking,
        resources=ResourceMonitor(),
        browser=browser,
        audit=AuditLog(workspace),
        usage=UsageTracker(workspace),
        cost=CostTracker(),
        recording=RecordingSession(),
        network_proxy=proxy,
        visual_regression=VisualRegressionManager(workspace),
        observations=ObservationLog(workspace),
        flows=FlowManager(workspace),
        session_manager=SessionManager(workspace, session_id="test_session"),
        memory=AgentMemory(workspace),
        goal_checker=GoalChecker(),
        cassettes=CassetteStore(workspace),
        test_runner=TestRunner(workspace),
        webhooks=WebhookReceiver(),
        port_scanner=port_scanner,
        context=ContextEngine(workspace),
    )


# ---------------------------------------------------------------------------
# app_client
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture()
async def app_client(tmp_workspace: Path):
    """
    Async httpx client wired to the FastAPI app with services pre-injected.

    ``httpx.AsyncClient`` with ``ASGITransport`` does *not* trigger the ASGI
    lifespan, so we bypass the lifespan entirely by injecting a fully-wired
    ``AppServices`` instance (with mocked browser / proxy) directly onto
    ``app.state`` before any requests are made.
    """
    import app.main as _main  # noqa: PLC0415

    services = _build_services(tmp_workspace)
    settings = Settings(
        project_dir=tmp_workspace,
        session_id="test_session",
        enable_host_subprocess=False,
        sandbox_mode="demo",
    )

    # Inject services and settings; restore originals on teardown so
    # tests that run in the same process don't leak state.
    prev_services = getattr(_main.app.state, "services", _SENTINEL)
    prev_settings = getattr(_main.app.state, "settings", _SENTINEL)

    _main.app.state.services = services
    _main.app.state.settings = settings

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=_main.app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        if prev_services is _SENTINEL:
            try:
                del _main.app.state._state["services"]
            except (KeyError, AttributeError):
                pass
        else:
            _main.app.state.services = prev_services

        if prev_settings is _SENTINEL:
            try:
                del _main.app.state._state["settings"]
            except (KeyError, AttributeError):
                pass
        else:
            _main.app.state.settings = prev_settings


_SENTINEL = object()  # used to detect "attribute was not set"
