import json
import os
from typing import Any

from app.config import get_settings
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
from app.features.tool_schemas import ToolInputError, validate_tool_input
from app.features.usage import UsageTracker
from app.features.visual_regression import VisualRegressionManager
from app.features.webhooks import WebhookReceiver
from app.sandbox.browser import BrowserController
from app.sandbox.filesystem import WorkspaceFilesystem
from app.sandbox.manager import SandboxManager
from app.services import AppServices
from app.ws.events import event_bus
from mcp.server import Server
from mcp.types import (
    GetPromptResult,
    ImageContent,
    Prompt,
    PromptArgument,
    PromptMessage,
    Resource,
    TextContent,
    Tool,
)

try:
    from mcp.types import EmbeddedResource, ResourceContents, TextResourceContents
    _MCP_RESOURCES = True
except ImportError:
    _MCP_RESOURCES = False

server = Server("agentdesk")
_services: AppServices | None = None
_browser_started: bool = False


async def ensure_services() -> AppServices:
    global _services, _browser_started
    if _services is None:
        settings = get_settings()
        workspace = settings.workspace_dir

        # Sandbox configuration from env vars (set by agentdesk-mcp.mjs)
        isolated = os.environ.get("AGENTDESK_ISOLATED", "").lower() in {"1", "true", "yes"}
        _max_calls_env = os.environ.get("AGENTDESK_MAX_TOOL_CALLS")
        _max_dur_env = os.environ.get("AGENTDESK_MAX_DURATION")
        session_mgr = SessionManager(
            workspace_dir=workspace,
            session_id=settings.session_id,
            isolated=isolated,
            max_tool_calls=int(_max_calls_env) if _max_calls_env else None,
            max_duration_seconds=float(_max_dur_env) if _max_dur_env else None,
        )
        # When isolated, all file/shell operations target the session workspace copy
        effective_workspace = session_mgr.effective_workspace

        mocking = MockingEngine()
        _services = AppServices(
            sandbox=SandboxManager(
                session_id=settings.session_id,
                project_dir=effective_workspace,
                allow_host_subprocess=settings.enable_host_subprocess,
                target_url=settings.target_url,
            ),
            filesystem=WorkspaceFilesystem(effective_workspace),
            guardrails=GuardrailsEngine(effective_workspace),
            snapshots=SnapshotManager(effective_workspace, enable_git_snapshots=settings.enable_git_snapshots),
            mocking=mocking,
            resources=ResourceMonitor(),
            browser=BrowserController(localhost_host=settings.browser_localhost_host, mocking_engine=mocking),
            audit=AuditLog(effective_workspace, settings.audit_log_path),
            usage=UsageTracker(effective_workspace),
            cost=CostTracker(),
            recording=RecordingSession(),
            network_proxy=NetworkProxy(),
            visual_regression=VisualRegressionManager(effective_workspace),
            observations=ObservationLog(effective_workspace),
            flows=FlowManager(effective_workspace),
            session_manager=session_mgr,
            memory=AgentMemory(effective_workspace),
            goal_checker=GoalChecker(),
            cassettes=CassetteStore(effective_workspace),
            test_runner=TestRunner(effective_workspace),
            webhooks=WebhookReceiver(),
            port_scanner=PortScanner(),
            context=ContextEngine(effective_workspace),
        )

        # FREE_MODE: auto-enable mocking for zero-cost local operation
        free_mode = os.environ.get("AGENTDESK_FREE_MODE", "").lower() in {"1", "true", "yes"}
        if free_mode:
            _services.mocking.set_enabled(True)
            _services.mocking.set_scenario("success")
    if not _browser_started:
        await _services.browser.start()
        _browser_started = True
    return _services


# ── Tool definitions ──────────────────────────────────────────────────────────

@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="execute_command",
            description=(
                "Execute a shell command in the workspace sandbox. "
                "Returns stdout, stderr, exit_code, snapshot hash, and — if the target app is reachable — "
                "an automatic screenshot so you can see the visual result without a separate tool call."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout": {"type": "integer", "default": 30, "description": "Timeout in seconds (1–600). Default 30."},
                    "workdir": {"type": "string"},
                    "auto_screenshot": {
                        "type": "boolean",
                        "default": True,
                        "description": "Take a screenshot after the command if exit_code is 0 and a target URL is configured",
                    },
                },
                "required": ["command"],
            },
        ),
        Tool(
            name="read_write_file",
            description="Read, write, list, delete, or check files in the workspace. Always read before editing.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "action": {"type": "string", "enum": ["read", "write", "list", "delete", "exists"]},
                    "content": {"type": "string"},
                },
                "required": ["path", "action"],
            },
        ),
        Tool(
            name="view_browser_state",
            description=(
                "Control the Playwright browser and return screenshot + DOM. "
                "Actions: screenshot, navigate, click, click_xy, type, scroll, hover, keypress, select, wait, reload, "
                "screenshot_responsive (desktop+tablet+mobile), screenshot_element (crop to selector), "
                "watch (detect DOM changes over time), screenshot_a11y (+ accessibility violations), "
                "dom_snapshot (structured interactive elements for semantic diff)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "action": {
                        "type": "string",
                        "enum": [
                            "screenshot", "navigate", "click", "click_xy", "type", "scroll",
                            "hover", "keypress", "select", "wait", "reload",
                            "screenshot_responsive", "screenshot_element", "watch",
                            "screenshot_a11y", "dom_snapshot",
                        ],
                        "default": "screenshot",
                    },
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                    "x": {"type": "number"},
                    "y": {"type": "number"},
                    "scroll_y": {"type": "integer", "default": 600},
                    "timeout_ms": {"type": "integer", "default": 10000},
                    "full_page": {"type": "boolean", "default": True},
                    "record_observation": {
                        "type": "boolean",
                        "default": True,
                        "description": "Persist this observation to the cross-session log",
                    },
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="manage_snapshots",
            description=(
                "Manage workspace snapshots. "
                "list: show all snapshots. "
                "create: take a new snapshot with an optional label. "
                "rollback: revert workspace to a previous snapshot. "
                "diff: show what changed between two snapshots (or snapshot → HEAD)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["list", "create", "rollback", "diff"]},
                    "snapshot_id": {"type": "string", "description": "Target snapshot ID (rollback / diff)"},
                    "label": {"type": "string", "description": "Human-readable label for the new snapshot (create)"},
                    "base_snapshot_id": {"type": "string", "description": "Base snapshot for diff (defaults to HEAD)"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="search_workspace",
            description="Full-text search across all workspace files. Supports regex and case-sensitive modes.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "regex": {"type": "boolean", "default": False},
                    "case_sensitive": {"type": "boolean", "default": False},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="get_cost_stats",
            description="Get LLM API cost tracking stats for this session (mock API calls).",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="visual_regression",
            description=(
                "Manage visual regression baselines. "
                "save_baseline: store current screenshot as golden reference. "
                "compare: diff current screenshot against baseline, returns pixel diff image and changed fraction. "
                "list: show all saved baselines. "
                "delete: remove a baseline."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["save_baseline", "compare", "list", "delete"]},
                    "url": {"type": "string", "description": "App URL to screenshot for save/compare"},
                    "name": {"type": "string", "description": "Human-readable baseline name (optional)"},
                    "key": {"type": "string", "description": "Baseline key for delete"},
                    "threshold": {
                        "type": "number",
                        "default": 0.02,
                        "description": "Fraction of pixels allowed to differ before flagging regression (0.02 = 2%)",
                    },
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="observations",
            description=(
                "Query the persistent cross-session observation log. "
                "Every browser action is automatically recorded. "
                "Filter by URL, keyword, errors-only, or regressions-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["query", "clear"], "default": "query"},
                    "url": {"type": "string", "description": "Filter by URL substring"},
                    "keyword": {"type": "string", "description": "Filter by keyword in any field"},
                    "only_errors": {"type": "boolean", "default": False},
                    "only_regressions": {"type": "boolean", "default": False},
                    "limit": {"type": "integer", "default": 20},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="manage_flows",
            description=(
                "Record and replay browser test flows. "
                "start_recording: begin capturing steps. "
                "record_step: add a step to the active recording. "
                "stop_recording: save the flow to .agentdesk/flows/. "
                "replay: re-execute a saved flow and return pass/fail per step with screenshots. "
                "export_playwright: generate a Playwright .spec.ts test file from a saved flow — "
                "the file is written to tests/agentdesk/ and survives independently of AgentDesk. "
                "list: show saved flows. "
                "delete: remove a flow."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["start_recording", "record_step", "stop_recording", "replay", "export_playwright", "list", "delete"],
                    },
                    "name": {"type": "string", "description": "Flow name"},
                    "base_url": {"type": "string", "description": "App URL for replay"},
                    "step_action": {
                        "type": "string",
                        "description": "Browser action for record_step (screenshot, click, type, etc.)",
                    },
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "key": {"type": "string"},
                    "url": {"type": "string"},
                    "output_dir": {
                        "type": "string",
                        "description": "Directory to write the .spec.ts file (default: tests/agentdesk/)",
                    },
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="configure_network_mock",
            description=(
                "Add, list, or clear per-request network mock rules for the Playwright browser. "
                "Rules match by URL substring — matching requests return your custom JSON response. "
                "Useful for testing error states, loading states, and API edge cases without modifying app code."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["add", "list", "clear"]},
                    "pattern": {"type": "string", "description": "URL substring to match (add only)"},
                    "status": {"type": "integer", "default": 200, "description": "HTTP status to return"},
                    "body": {"type": "object", "description": "JSON body to return"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="check_target_url",
            description=(
                "Check if the target app URL is reachable. "
                "If not, auto-detects running dev servers on common ports and suggests the start command."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to check (defaults to configured target URL)"},
                },
            },
        ),
        Tool(
            name="computer_use",
            description=(
                "Safe 'computer use' arms for autonomous agents acting on real systems.\n"
                "clipboard_read: read current clipboard text.\n"
                "clipboard_write: write text to clipboard (max 64 KB).\n"
                "http_request: make a direct HTTP request (GET/POST/…) with optional domain policy "
                "— faster and lighter than the Playwright browser, ideal for APIs.\n"
                "notify: send a desktop notification to the human operator.\n\n"
                "Browser profile can be changed via the AGENTDESK_BROWSER_PROFILE env var "
                "(dev | web | research | automation)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["clipboard_read", "clipboard_write", "http_request", "notify"],
                    },
                    # clipboard_write
                    "text": {"type": "string", "description": "Text to write (clipboard_write) or notification body (notify)"},
                    # http_request
                    "method": {"type": "string", "default": "GET", "description": "HTTP method"},
                    "url": {"type": "string", "description": "URL to request"},
                    "headers": {"type": "object", "description": "HTTP headers"},
                    "body": {"description": "Request body (JSON object or string)"},
                    "timeout": {"type": "number", "default": 30, "description": "Request timeout in seconds"},
                    "allowed_domains": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Restrict requests to these domains (empty = all allowed)",
                    },
                    "blocked_domains": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Block requests to these domains",
                    },
                    "allow_post": {"type": "boolean", "default": True},
                    # notify
                    "title": {"type": "string", "description": "Notification title"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="manage_session",
            description=(
                "Inspect and control the current agent sandbox session. "
                "info: current session state (ID, elapsed time, tool calls used, limits, workspace path). "
                "checkpoint: save a named snapshot of the workspace — use before risky changes. "
                "restore: revert workspace to a named checkpoint. "
                "list_checkpoints: list all saved checkpoints."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["info", "checkpoint", "restore", "list_checkpoints"],
                        "default": "info",
                    },
                    "name": {
                        "type": "string",
                        "description": "Checkpoint name (required for checkpoint and restore)",
                    },
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="assert_goal",
            description=(
                "Verify that the current browser state meets a declared goal — zero LLM cost, fully offline.\n\n"
                "Natural language patterns (no parameters needed):\n"
                "  'Login button is visible'  → DOM text/selector check\n"
                "  'text \"Welcome\" is present' → page body contains literal text\n"
                "  'url contains \"/dashboard\"' → URL substring check\n"
                "  'no console errors'         → console is clean\n"
                "  'js: document.title === \"Home\"' → arbitrary JS expression\n\n"
                "Structured overrides (win over NL):\n"
                "  selector, contains_text, js_expression, url_contains"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "Natural-language goal description"},
                    "url": {"type": "string", "description": "URL to check (defaults to configured target URL)"},
                    "selector": {"type": "string", "description": "CSS selector that must exist"},
                    "contains_text": {"type": "string", "description": "Text that must be present in page body"},
                    "js_expression": {"type": "string", "description": "JS expression that must be truthy"},
                    "url_contains": {"type": "string", "description": "URL must contain this substring"},
                },
                "required": ["goal"],
            },
        ),
        Tool(
            name="agent_memory",
            description=(
                "Persistent key-value memory store for autonomous agents. "
                "Survives across MCP sessions — stored in .agentdesk/memory.json.\n\n"
                "set: store any JSON value (optional ttl in seconds).\n"
                "get: retrieve a value (returns null if missing/expired).\n"
                "delete: remove a key.\n"
                "list: list all keys (optionally filtered by prefix) with TTL info.\n"
                "append: append item to a stored list (auto-creates it, caps at max_length).\n"
                "clear: delete all keys matching a prefix (or all if no prefix)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["set", "get", "delete", "list", "append", "clear"],
                    },
                    "key": {"type": "string", "description": "Memory key"},
                    "value": {"description": "Value to store (any JSON type) — required for set/append"},
                    "ttl": {"type": "integer", "description": "Time-to-live in seconds (set only)"},
                    "prefix": {"type": "string", "description": "Key prefix filter (list/clear only)"},
                    "max_length": {"type": "integer", "default": 100, "description": "Max list length (append only)"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="generate_report",
            description=(
                "Generate a self-contained HTML + JSON session report. "
                "Summarises tool calls, goal assertion results, errors, duration, and tool breakdown. "
                "Writes to .agentdesk/sessions/{id}/report.html and report.json. "
                "Returns the summary dict. Use at end of an agent run to record what happened."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "session_id": {
                        "type": "string",
                        "description": "Session ID to report on (defaults to current session)",
                    },
                },
            },
        ),
        Tool(
            name="diff_workspace",
            description=(
                "Show what changed in the workspace since the last git commit (or any ref). "
                "Returns a structured list of changed files with per-file line diffs — "
                "essential for autonomous agents to verify what they actually modified.\n\n"
                "base: git ref to diff against (default: HEAD). "
                "staged: diff staged changes only. "
                "path_filter: restrict to files matching this glob (e.g. '*.py')."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "base": {"type": "string", "default": "HEAD", "description": "Git ref to diff against"},
                    "staged": {"type": "boolean", "default": False},
                    "path_filter": {"type": "string", "description": "Glob pattern to filter files"},
                },
            },
        ),
        Tool(
            name="run_tests",
            description=(
                "Run the project test suite and return structured pass/fail results. "
                "Auto-detects pytest, jest, or vitest from project config. "
                "Returns: passed, failed, errors, skipped counts + per-test details."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "framework": {
                        "type": "string",
                        "enum": ["auto", "pytest", "jest", "vitest"],
                        "default": "auto",
                    },
                    "pattern": {"type": "string", "description": "Test file pattern or test name filter"},
                    "timeout": {"type": "integer", "default": 120, "description": "Timeout in seconds"},
                },
            },
        ),
        Tool(
            name="manage_cassettes",
            description=(
                "Manage the API record & replay cassette library.\n\n"
                "list: show all recorded cassettes (optionally filter by service).\n"
                "delete: remove a cassette by ID.\n"
                "clear: delete all cassettes (optionally for one service).\n"
                "stats: cassette count, services, disk usage.\n"
                "enable_record: start recording new cassettes when calling real APIs.\n"
                "disable_record: stop recording.\n"
                "enable_replay: serve cassettes instead of static fixtures.\n"
                "disable_replay: fall back to static fixtures.\n\n"
                "Mocked services: OpenAI, Anthropic, Stripe, SendGrid, Twilio, GitHub, Slack."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["list", "delete", "clear", "stats", "enable_record", "disable_record", "enable_replay", "disable_replay"],
                    },
                    "cassette_id": {"type": "string", "description": "Cassette ID for delete"},
                    "service": {"type": "string", "description": "Service filter for list/clear"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="wait_for_event",
            description=(
                "Block until an external system posts to a webhook endpoint, then return the payload. "
                "Use this to build event-driven agents that react to GitHub pushes, Stripe webhooks, "
                "Slack messages, etc., without polling.\n\n"
                "Webhook URL: POST /v1/webhooks/{name}\n"
                "Returns the event payload or null on timeout."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Webhook name (creates it if new)"},
                    "timeout": {"type": "number", "default": 30.0, "description": "Seconds to wait"},
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="configure_mock_scenario",
            description=(
                "Control the API mocking engine — switch named scenarios for zero-cost, offline operation.\n\n"
                "enable/disable: toggle mocking on/off.\n"
                "set_scenario: switch the active scenario:\n"
                "  success  → happy-path 200 responses (default)\n"
                "  error    → 4xx/5xx error responses (test error handling)\n"
                "  empty    → empty lists, 204s, zero results\n"
                "  timeout  → simulated network timeout\n"
                "  custom   → per-endpoint JSON overrides (pass custom_bodies)\n"
                "status: show current scenario, call counts, available domains.\n\n"
                "Mocked domains: OpenAI, Anthropic, Stripe, SendGrid, Twilio, GitHub, Slack."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["enable", "disable", "set_scenario", "status"],
                        "default": "status",
                    },
                    "scenario": {
                        "type": "string",
                        "enum": ["success", "error", "empty", "timeout", "custom"],
                        "description": "Scenario to activate (set_scenario only)",
                    },
                    "custom_bodies": {
                        "type": "object",
                        "description": "Per-endpoint JSON overrides for 'custom' scenario. Keys match domain/path substrings.",
                    },
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="get_project_context",
            description=(
                "Returns persistent project context: detected framework/stack, current goal, "
                "project notes, and recent file changes. "
                "Call this at the start of every session to orient yourself. "
                "Survives restarts — context accumulates across sessions."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "reindex": {
                        "type": "boolean",
                        "default": False,
                        "description": "Re-scan the codebase (slower but up-to-date)",
                    },
                },
            },
        ),
        Tool(
            name="set_agent_goal",
            description=(
                "Store the current task goal so it persists across tool calls and sessions. "
                "Call this with the user's request at the start of every task. "
                "The goal is included in get_project_context and visible in the dashboard."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "What needs to be accomplished"},
                    "context": {"type": "string", "description": "Additional context, constraints, or acceptance criteria"},
                },
                "required": ["goal"],
            },
        ),
        Tool(
            name="add_project_note",
            description=(
                "Add a persistent note about the project that survives across sessions. "
                "Use for: architecture decisions, gotchas, 'do not touch' warnings, known issues, "
                "auth patterns, database schemas, environment requirements. "
                "Notes are returned by get_project_context."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "note": {"type": "string", "description": "The note to add"},
                    "category": {
                        "type": "string",
                        "enum": ["general", "architecture", "gotcha", "auth", "database", "api", "testing"],
                        "default": "general",
                    },
                },
                "required": ["note"],
            },
        ),
        Tool(
            name="scan_dev_servers",
            description=(
                "Scan localhost ports to find running dev servers. "
                "Returns port, URL, detected framework, and page title for each server found. "
                "Use this when you don't know the app URL — it finds the running app automatically."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "auto_navigate": {
                        "type": "boolean",
                        "default": True,
                        "description": "Automatically navigate the browser to the first detected server",
                    },
                },
            },
        ),
        Tool(
            name="sandbox_status",
            description=(
                "Return a full snapshot of the current sandbox state: CPU & RAM usage, "
                "open dev-server ports, recent snapshots, session info, mocking status, "
                "and the configured target URL. Call this to orient yourself at any time."
            ),
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="guardrail_policy",
            description=(
                "Inspect and modify the guardrail policy at runtime.\n\n"
                "get: return the full policy (built-in patterns, project rules, runtime rules, protected paths).\n"
                "add_rule: add a temporary blocked-command regex (survives until restart).\n"
                "remove_rule: remove a previously added runtime rule.\n"
                "check: dry-run a command to see whether it would be blocked — and why."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["get", "add_rule", "remove_rule", "check"],
                        "default": "get",
                    },
                    "pattern": {"type": "string", "description": "Regex pattern to add/remove (add_rule / remove_rule)"},
                    "command": {"type": "string", "description": "Command to dry-run (check)"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="log_stream",
            description=(
                "Read recent WebSocket events buffered by the AgentDesk event bus — "
                "stdout/stderr output, browser events, guardrail blocks, goal results, etc.\n\n"
                "session_id: which session to read (defaults to current). "
                "event_type: filter by event type string. "
                "pattern: case-insensitive regex filter over the full event body. "
                "limit: max events to return (default 50, max 200)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "session_id": {"type": "string", "description": "Session ID (defaults to current session)"},
                    "event_type": {"type": "string", "description": "Filter by event type (e.g. 'command_output', 'browser_action')"},
                    "pattern": {"type": "string", "description": "Case-insensitive regex to match anywhere in the event"},
                    "limit": {"type": "integer", "default": 50, "description": "Max events to return (1–200)"},
                },
            },
        ),
        Tool(
            name="mock_api_manager",
            description=(
                "CRUD for custom mock HTTP endpoints served at /v1/mock/custom/<path>.\n\n"
                "add: register a new mock endpoint (method + path + status + body + optional delay).\n"
                "list: show all registered custom endpoints.\n"
                "delete: remove an endpoint by key (METHOD:/path).\n"
                "clear: remove all custom endpoints.\n\n"
                "Example: add GET /api/users → [{\"id\":1,\"name\":\"Alice\"}] with status 200.\n"
                "The endpoint is immediately available at POST /v1/mock/custom/api/users."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["add", "list", "delete", "clear"],
                        "default": "list",
                    },
                    "method": {"type": "string", "default": "GET", "description": "HTTP method (add only)"},
                    "path": {"type": "string", "description": "URL path, e.g. /api/users (add only)"},
                    "status": {"type": "integer", "default": 200, "description": "HTTP status code to return (add only)"},
                    "body": {"description": "JSON body to return — any JSON value (add only)"},
                    "delay_ms": {"type": "integer", "default": 0, "description": "Simulated latency in milliseconds (add only)"},
                    "key": {"type": "string", "description": "Endpoint key METHOD:/path (delete only)"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="approval_gate",
            description=(
                "Pause execution and ask the human operator for approval before proceeding.\n\n"
                "request: emit an AWAITING_APPROVAL event over WebSocket and block until the operator "
                "responds (allow or deny) or the timeout elapses.\n"
                "resolve: programmatically resolve a pending approval (useful for testing).\n\n"
                "Use this before any irreversible action: deploying to production, sending emails, "
                "deleting data, making financial transactions."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["request", "resolve"],
                        "default": "request",
                    },
                    "message": {"type": "string", "description": "Human-readable description of what is about to happen"},
                    "details": {"type": "object", "description": "Structured details (command, target, estimated impact, etc.)"},
                    "timeout": {"type": "integer", "default": 120, "description": "Seconds to wait for human response"},
                    "session_id": {"type": "string", "description": "Session ID (defaults to current session)"},
                    "request_id": {"type": "string", "description": "ID of the pending request to resolve (resolve only)"},
                    "allow": {"type": "boolean", "description": "Whether to allow or deny (resolve only)"},
                },
                "required": ["action"],
            },
        ),
    ]


# ── MCP Resources ─────────────────────────────────────────────────────────────

@server.list_resources()
async def list_resources() -> list[Resource]:
    """Expose workspace files, session logs, and agent memory as MCP resources."""
    services = await ensure_services()
    resources: list[Resource] = []

    # Workspace files (top-level + one level deep, text files only)
    try:
        workspace = services.filesystem.workspace_dir
        for p in sorted(workspace.rglob("*")):
            if p.is_file() and not any(part.startswith(".") or part in {"node_modules", "__pycache__", "dist", ".git"} for part in p.parts):
                rel = p.relative_to(workspace)
                suffix = p.suffix.lower()
                mime = "text/plain"
                if suffix in {".json", ".jsonl"}:
                    mime = "application/json"
                elif suffix in {".html", ".htm"}:
                    mime = "text/html"
                elif suffix in {".py"}:
                    mime = "text/x-python"
                elif suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs"}:
                    mime = "text/javascript"
                resources.append(Resource(
                    uri=f"file://workspace/{rel.as_posix()}",
                    name=str(rel),
                    description=f"Workspace file: {rel}",
                    mimeType=mime,
                ))
                if len(resources) >= 100:
                    break
    except Exception:
        pass

    # Session audit log
    try:
        session_dir = services.session_manager.session_dir
        audit_file = session_dir.parent.parent / "audit.jsonl"
        if not audit_file.exists():
            audit_file = services.filesystem.workspace_dir / ".agentdesk" / "audit.jsonl"
        if audit_file.exists():
            resources.append(Resource(
                uri="agentdesk://session/audit",
                name="Session Audit Log",
                description="JSONL log of all tool calls in this session",
                mimeType="application/json",
            ))
    except Exception:
        pass

    # Agent memory
    resources.append(Resource(
        uri="agentdesk://memory",
        name="Agent Memory",
        description="Persistent key-value memory store (.agentdesk/memory.json)",
        mimeType="application/json",
    ))

    # Cassette library summary
    try:
        stats = services.cassettes.stats()
        if stats.get("total", 0) > 0:
            resources.append(Resource(
                uri="agentdesk://cassettes",
                name=f"API Cassettes ({stats['total']} recorded)",
                description="Recorded API response cassettes for offline replay",
                mimeType="application/json",
            ))
    except Exception:
        pass

    return resources


@server.read_resource()
async def read_resource(uri: str) -> str:
    """Read a workspace file, session log, memory, or cassette library."""
    services = await ensure_services()

    if uri.startswith("file://workspace/"):
        rel_path = uri[len("file://workspace/"):]
        try:
            content = await services.filesystem.read_text(rel_path)
            return content
        except Exception as exc:
            return json.dumps({"error": str(exc)})

    if uri == "agentdesk://session/audit":
        try:
            workspace = services.filesystem.workspace_dir
            audit_file = workspace / ".agentdesk" / "audit.jsonl"
            if audit_file.exists():
                return audit_file.read_text(encoding="utf-8")
            return "[]"
        except Exception as exc:
            return json.dumps({"error": str(exc)})

    if uri == "agentdesk://memory":
        try:
            items = services.memory.list()
            return json.dumps(items, indent=2)
        except Exception as exc:
            return json.dumps({"error": str(exc)})

    if uri == "agentdesk://cassettes":
        try:
            return json.dumps(services.cassettes.list(), indent=2)
        except Exception as exc:
            return json.dumps({"error": str(exc)})

    return json.dumps({"error": f"Unknown resource URI: {uri}"})


# ── MCP Prompts ────────────────────────────────────────────────────────────────

_PROMPTS = {
    "debug-crash": {
        "description": "Analyse a crash/error and implement a fix",
        "arguments": [
            {"name": "error", "description": "The error message or stack trace", "required": True},
            {"name": "file", "description": "File where the error occurred (optional)", "required": False},
        ],
        "template": (
            "You are debugging a crash in the workspace. Here is the error:\n\n"
            "```\n{error}\n```\n\n"
            "{file_hint}"
            "Steps:\n"
            "1. Use `read_write_file` to read the relevant file(s)\n"
            "2. Use `execute_command` to reproduce the error\n"
            "3. Identify the root cause\n"
            "4. Apply a minimal fix\n"
            "5. Use `run_tests` to verify the fix\n"
            "6. Use `assert_goal` to confirm the app behaves correctly"
        ),
    },
    "implement-feature": {
        "description": "Implement a new feature from a specification",
        "arguments": [
            {"name": "spec", "description": "Feature description or requirements", "required": True},
        ],
        "template": (
            "Implement the following feature in the workspace:\n\n{spec}\n\n"
            "Steps:\n"
            "1. Use `read_write_file action=list` to understand the project structure\n"
            "2. Use `manage_session action=checkpoint name=before-feature` to save a restore point\n"
            "3. Implement the feature with minimal changes\n"
            "4. Use `run_tests` to verify nothing broke\n"
            "5. Use `diff_workspace` to review all changes\n"
            "6. Use `assert_goal` to verify the feature works end-to-end"
        ),
    },
    "test-coverage": {
        "description": "Find untested code and write tests for it",
        "arguments": [
            {"name": "target", "description": "Module or file to analyse (optional, defaults to all)", "required": False},
        ],
        "template": (
            "Analyse test coverage{target_hint} and write tests for untested code.\n\n"
            "Steps:\n"
            "1. Use `run_tests framework=auto` to see current passing tests\n"
            "2. Use `execute_command command=\"python -m pytest --co -q\"` to list all collected tests\n"
            "3. Read the source files to identify untested functions/branches\n"
            "4. Write new tests using the existing test style\n"
            "5. Run tests again to confirm the new tests pass"
        ),
    },
    "api-integration": {
        "description": "Integrate an external API with zero-cost local testing",
        "arguments": [
            {"name": "api", "description": "API name (e.g. OpenAI, Stripe, GitHub)", "required": True},
            {"name": "goal", "description": "What the integration should do", "required": True},
        ],
        "template": (
            "Integrate {api} into the workspace to: {goal}\n\n"
            "Steps:\n"
            "1. Use `configure_mock_scenario action=enable` + `action=set_scenario scenario=success` for zero-cost testing\n"
            "2. Implement the integration code\n"
            "3. Test against the mock — use `view_browser_state` to verify the UI\n"
            "4. Use `assert_goal` to verify the integration works correctly\n"
            "5. Use `manage_cassettes action=enable_record` to record real responses when ready\n"
            "6. Make one real API call — the response is saved as a cassette\n"
            "7. Switch back to cassette replay for free offline testing forever"
        ),
    },
    "performance-audit": {
        "description": "Find performance bottlenecks in the app",
        "arguments": [
            {"name": "url", "description": "App URL to audit", "required": False},
        ],
        "template": (
            "Audit performance of the app{url_hint}.\n\n"
            "Steps:\n"
            "1. Use `view_browser_state action=screenshot` to load and baseline the page\n"
            "2. Use `execute_command` to run a profiler or lighthouse-style audit\n"
            "3. Check for: large bundle sizes, N+1 queries, unindexed DB lookups, blocking renders\n"
            "4. Implement the highest-impact fix\n"
            "5. Use `visual_regression action=compare` to ensure no visual regressions\n"
            "6. Use `run_tests` to confirm correctness"
        ),
    },
}


@server.list_prompts()
async def list_prompts() -> list[Prompt]:
    return [
        Prompt(
            name=name,
            description=data["description"],
            arguments=[
                PromptArgument(
                    name=a["name"],
                    description=a["description"],
                    required=a.get("required", False),
                )
                for a in data.get("arguments", [])
            ],
        )
        for name, data in _PROMPTS.items()
    ]


@server.get_prompt()
async def get_prompt(name: str, arguments: dict[str, str] | None = None) -> GetPromptResult:
    args = arguments or {}
    if name not in _PROMPTS:
        raise ValueError(f"Unknown prompt: {name}. Available: {list(_PROMPTS)}")

    data = _PROMPTS[name]
    template = data["template"]

    # Interpolate arguments
    rendered = template
    for k, v in args.items():
        rendered = rendered.replace(f"{{{k}}}", v)

    # Handle optional hint placeholders
    rendered = rendered.replace("{file_hint}", f"File: `{args['file']}`\n\n" if args.get("file") else "")
    rendered = rendered.replace("{target_hint}", f" for `{args['target']}`" if args.get("target") else "")
    rendered = rendered.replace("{url_hint}", f" at {args['url']}" if args.get("url") else "")

    return GetPromptResult(
        description=data["description"],
        messages=[
            PromptMessage(
                role="user",
                content=TextContent(type="text", text=rendered),
            )
        ],
    )


# ── Tool handlers ─────────────────────────────────────────────────────────────

@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent | ImageContent]:
    services = await ensure_services()

    # Enforce sandbox limits on every tool call (no-op when no limits are set)
    services.session_manager.check_and_increment()

    # Pydantic input validation — fast-fail with a clear error message
    try:
        arguments = validate_tool_input(name, arguments)
    except ToolInputError as exc:
        return [TextContent(type="text", text=json.dumps({"error": f"Invalid input: {exc}"}))]

    # ── execute_command ──────────────────────────────────────────────────────
    if name == "execute_command":
        command = str(arguments["command"])
        guardrail = services.guardrails.check(command)
        if guardrail.blocked:
            services.audit.record("guardrail_blocked", {"command": command, "reason": guardrail.reason, "source": "mcp"})
            return [TextContent(type="text", text=f"Command blocked by guardrail: {guardrail.reason}")]
        snapshot = services.snapshots.create_snapshot(f"before command {command[:40]}")
        result = await services.sandbox.execute(
            command,
            timeout=int(arguments.get("timeout", 30)),
            workdir=arguments.get("workdir"),
        )
        result.snapshot_created = True
        result.snapshot_hash = snapshot.hash or snapshot.id
        services.audit.record(
            "command_executed",
            {"command": command, "exit_code": result.exit_code, "duration_ms": result.duration_ms, "source": "mcp"},
        )
        contents: list[TextContent | ImageContent] = [TextContent(type="text", text=result.model_dump_json())]

        # Auto-screenshot if build succeeded and a target URL is configured
        if arguments.get("auto_screenshot", True) and result.exit_code == 0:
            target_url = services.sandbox.get_session().target_url
            if target_url:
                try:
                    preview = await services.browser.act(url=target_url, action="screenshot")
                    services.observations.record(
                        url=target_url,
                        action="auto_screenshot_post_command",
                        dom_summary=preview.dom_summary,
                        console_errors=preview.console_errors,
                        error_stacks=preview.error_stacks,
                    )
                    if preview.screenshot:
                        contents.append(ImageContent(
                            type="image",
                            data=preview.screenshot.split(",", 1)[-1],
                            mimeType="image/png",
                        ))
                except Exception:
                    pass

        return contents

    # ── read_write_file ──────────────────────────────────────────────────────
    if name == "read_write_file":
        action = str(arguments["action"])
        path = str(arguments["path"])
        if action == "read":
            reason = services.guardrails.check_file_access(path, write=False)
            if reason:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": reason}))]
            content = await services.filesystem.read_text(path)
            services.audit.record("file_read", {"path": path, "source": "mcp"})
            return [TextContent(type="text", text=json.dumps({"success": True, "path": path, "content": content}))]
        if action == "write":
            reason = services.guardrails.check_file_access(path, write=True)
            if reason:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": reason}))]
            content = str(arguments.get("content", ""))
            services.snapshots.create_snapshot(f"before write {path}")
            bytes_written = await services.filesystem.write_text(path, content)
            services.audit.record("file_written", {"path": path, "bytes": bytes_written, "source": "mcp"})
            services.context.record_change(arguments.get("path", ""), "written")
            return [TextContent(type="text", text=json.dumps({"success": True, "path": path, "bytes": bytes_written}))]
        if action == "list":
            tree = [node.model_dump() for node in services.filesystem.tree()]
            return [TextContent(type="text", text=json.dumps({"success": True, "tree": tree}))]
        if action == "exists":
            exists = services.filesystem.resolve_path(path).exists()
            return [TextContent(type="text", text=json.dumps({"success": True, "path": path, "exists": exists}))]
        if action == "delete":
            reason = services.guardrails.check_file_access(path, write=True)
            if reason:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": reason}))]
            services.snapshots.create_snapshot(f"before delete {path}")
            await services.filesystem.delete(path)
            services.audit.record("file_deleted", {"path": path, "source": "mcp"})
            return [TextContent(type="text", text=json.dumps({"success": True, "path": path}))]
        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {action}"}))]

    # ── view_browser_state ───────────────────────────────────────────────────
    if name == "view_browser_state":
        # Auto-detect URL if not provided
        if not arguments.get("url"):
            configured = services.sandbox.get_session().target_url
            detected = services.port_scanner.get_primary_url()
            fallback = configured or detected
            if fallback:
                arguments["url"] = fallback
        target_url = str(arguments.get("url") or services.sandbox.get_session().target_url or "")
        if not target_url:
            return [TextContent(type="text", text="No target URL. Pass url or start AgentDesk with --target-url.")]
        action = str(arguments.get("action", "screenshot"))
        preview = await services.browser.act(
            url=target_url,
            action=action,
            selector=arguments.get("selector"),
            text=arguments.get("text"),
            key=arguments.get("key"),
            value=arguments.get("value"),
            x=arguments.get("x"),
            y=arguments.get("y"),
            scroll_y=int(arguments.get("scroll_y", 600)),
            timeout_ms=int(arguments.get("timeout_ms", 10_000)),
            full_page=bool(arguments.get("full_page", True)),
        )
        services.audit.record("browser_action", {"action": action, "url": preview.url, "source": "mcp"})

        if arguments.get("record_observation", True):
            services.observations.record(
                url=target_url,
                action=action,
                dom_summary=preview.dom_summary,
                console_errors=preview.console_errors,
                error_stacks=preview.error_stacks,
                a11y_violations=[v.model_dump() for v in (preview.a11y_violations or [])],
            )

        meta = {
            "url": preview.url,
            "title": preview.title,
            "dom_summary": preview.dom_summary[:2000],
            "console_errors": preview.console_errors,
            "error_stacks": preview.error_stacks,
            "network_blocked": preview.network_blocked,
        }
        if preview.a11y_violations is not None:
            meta["a11y_violations"] = [v.model_dump() for v in preview.a11y_violations]
        if preview.interactive_elements is not None:
            meta["interactive_elements"] = [e.model_dump() for e in preview.interactive_elements[:50]]
        if preview.viewports:
            meta["viewports_available"] = list(preview.viewports.keys())

        contents: list[TextContent | ImageContent] = [TextContent(type="text", text=json.dumps(meta))]

        # Primary screenshot
        if preview.screenshot:
            contents.append(ImageContent(
                type="image",
                data=preview.screenshot.split(",", 1)[-1],
                mimeType="image/png",
            ))
        # Additional viewport images (responsive / watch frames)
        if preview.viewports:
            for vname, vdata in preview.viewports.items():
                if vname != "desktop" and vdata:
                    contents.append(ImageContent(
                        type="image",
                        data=vdata.split(",", 1)[-1],
                        mimeType="image/png",
                    ))
        return contents

    # ── manage_snapshots ─────────────────────────────────────────────────────
    if name == "manage_snapshots":
        action = str(arguments.get("action", "list"))
        if action == "list":
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "snapshots": [s.model_dump() for s in services.snapshots.list_snapshots()],
            }))]
        if action == "create":
            label = str(arguments.get("label") or "manual snapshot")
            snap = services.snapshots.create_snapshot(label)
            services.audit.record("snapshot_created", {"label": label, "snapshot_id": snap.id, "source": "mcp"})
            return [TextContent(type="text", text=json.dumps({"success": True, "snapshot": snap.model_dump()}))]
        if action == "rollback":
            sid = str(arguments.get("snapshot_id", ""))
            if not sid:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "snapshot_id required"}))]
            ok = services.snapshots.rollback(sid)
            if not ok:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Snapshot {sid!r} not found or git snapshots disabled"}))]
            services.audit.record("snapshot_rollback", {"snapshot_id": sid, "source": "mcp"})
            return [TextContent(type="text", text=json.dumps({"success": True, "snapshot_id": sid}))]
        if action == "diff":
            import subprocess as _sub
            workspace = services.filesystem.workspace_dir
            sid = str(arguments.get("snapshot_id") or "")
            base = str(arguments.get("base_snapshot_id") or "HEAD")
            # Resolve snapshot_id to its git hash if available
            if sid:
                target_snap = next(
                    (s for s in services.snapshots.list_snapshots() if s.id == sid or (s.hash and s.hash == sid)),
                    None,
                )
                ref_b = target_snap.hash if target_snap and target_snap.hash else sid
            else:
                ref_b = "HEAD"
            try:
                diff_r = _sub.run(
                    ["git", "diff", base, ref_b, "--unified=3", "--stat"],
                    cwd=workspace, capture_output=True, text=True, timeout=15,
                )
                diff_text = "\n".join(diff_r.stdout.splitlines()[:300])
                return [TextContent(type="text", text=json.dumps({
                    "success": True,
                    "base": base,
                    "target": ref_b,
                    "diff": diff_text,
                    "error": diff_r.stderr.strip() if diff_r.returncode != 0 else None,
                }))]
            except Exception as exc:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": str(exc)}))]
        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {action}"}))]

    # ── search_workspace ─────────────────────────────────────────────────────
    if name == "search_workspace":
        from app.features.search import search_workspace as _search
        query = str(arguments.get("query", ""))
        if not query:
            return [TextContent(type="text", text=json.dumps({"success": False, "error": "query required"}))]
        results = await _search(
            services.filesystem.workspace_dir,
            query,
            regex=bool(arguments.get("regex", False)),
            case_sensitive=bool(arguments.get("case_sensitive", False)),
        )
        return [TextContent(type="text", text=json.dumps({"success": True, "query": query, "results": results}))]

    # ── get_cost_stats ────────────────────────────────────────────────────────
    if name == "get_cost_stats":
        return [TextContent(type="text", text=json.dumps({"success": True, "stats": services.cost.get_stats()}))]

    # ── visual_regression ────────────────────────────────────────────────────
    if name == "visual_regression":
        vr_action = str(arguments.get("action", "list"))
        if vr_action == "list":
            return [TextContent(type="text", text=json.dumps({"success": True, "baselines": services.visual_regression.list_baselines()}))]
        if vr_action == "delete":
            key = str(arguments.get("key", ""))
            ok = services.visual_regression.delete_baseline(key)
            return [TextContent(type="text", text=json.dumps({"success": ok}))]
        if vr_action in {"save_baseline", "compare"}:
            url = str(arguments.get("url") or services.sandbox.get_session().target_url or "")
            if not url:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "url required"}))]
            preview = await services.browser.act(url=url, action="screenshot")
            if not preview.screenshot:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "Screenshot failed"}))]
            if vr_action == "save_baseline":
                result = services.visual_regression.save_baseline(url, preview.screenshot, name=arguments.get("name"))
                return [TextContent(type="text", text=json.dumps({"success": True, **result}))]
            # compare
            result = services.visual_regression.compare(
                url,
                preview.screenshot,
                name=arguments.get("name"),
                threshold=float(arguments.get("threshold", 0.02)),
            )
            services.observations.record(
                url=url,
                action="visual_regression_compare",
                regression=result.get("status") == "regression",
                changed_fraction=result.get("changed_fraction"),
            )
            contents: list[TextContent | ImageContent] = [TextContent(type="text", text=json.dumps({k: v for k, v in result.items() if k != "diff_image"}))]
            if result.get("diff_image"):
                contents.append(ImageContent(type="image", data=result["diff_image"].split(",", 1)[-1], mimeType="image/png"))
            return contents
        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {vr_action}"}))]

    # ── observations ─────────────────────────────────────────────────────────
    if name == "observations":
        obs_action = str(arguments.get("action", "query"))
        if obs_action == "clear":
            services.observations.clear()
            return [TextContent(type="text", text=json.dumps({"success": True}))]
        results = services.observations.query(
            url=arguments.get("url"),
            keyword=arguments.get("keyword"),
            only_errors=bool(arguments.get("only_errors", False)),
            only_regressions=bool(arguments.get("only_regressions", False)),
            limit=int(arguments.get("limit", 20)),
        )
        return [TextContent(type="text", text=json.dumps({"success": True, "count": len(results), "observations": results}))]

    # ── manage_flows ─────────────────────────────────────────────────────────
    if name == "manage_flows":
        fl_action = str(arguments.get("action", "list"))
        if fl_action == "list":
            return [TextContent(type="text", text=json.dumps({"success": True, "flows": services.flows.list_flows()}))]
        if fl_action == "delete":
            ok = services.flows.delete_flow(str(arguments.get("name", "")))
            return [TextContent(type="text", text=json.dumps({"success": ok}))]
        if fl_action == "start_recording":
            result = services.flows.start_recording(
                name=str(arguments.get("name", "untitled")),
                base_url=str(arguments.get("base_url") or services.sandbox.get_session().target_url or ""),
            )
            return [TextContent(type="text", text=json.dumps(result))]
        if fl_action == "record_step":
            result = services.flows.record_step(
                action=str(arguments.get("step_action", "screenshot")),
                selector=arguments.get("selector"),
                text=arguments.get("text"),
                key=arguments.get("key"),
                url=arguments.get("url"),
            )
            return [TextContent(type="text", text=json.dumps(result))]
        if fl_action == "stop_recording":
            result = services.flows.stop_recording()
            return [TextContent(type="text", text=json.dumps(result))]
        if fl_action == "replay":
            url = str(arguments.get("base_url") or services.sandbox.get_session().target_url or "")
            result = await services.flows.replay(
                name=str(arguments.get("name", "")),
                browser=services.browser,
                base_url=url,
            )
            step_images = [(i, s["screenshot"]) for i, s in enumerate(result.get("steps", [])) if s.get("screenshot")]
            summary = {k: v for k, v in result.items() if k != "steps"}
            summary["steps"] = [{k: v for k, v in s.items() if k != "screenshot"} for s in result.get("steps", [])]
            contents: list[TextContent | ImageContent] = [TextContent(type="text", text=json.dumps(summary))]
            for _, img in step_images[:10]:
                if img:
                    contents.append(ImageContent(type="image", data=img.split(",", 1)[-1], mimeType="image/png"))
            return contents
        if fl_action == "export_playwright":
            from pathlib import Path as _Path
            out_dir_arg = arguments.get("output_dir")
            out_dir = _Path(out_dir_arg) if out_dir_arg else None
            result = services.flows.export_playwright(
                name=str(arguments.get("name", "")),
                output_dir=out_dir,
            )
            if "error" in result:
                return [TextContent(type="text", text=json.dumps({"success": False, **result}))]
            # Return metadata + source code so the agent can see what was generated
            meta = {k: v for k, v in result.items() if k != "source"}
            return [
                TextContent(type="text", text=json.dumps({"success": True, **meta})),
                TextContent(type="text", text=f"```typescript\n{result['source']}\n```"),
            ]
        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {fl_action}"}))]

    # ── configure_network_mock ────────────────────────────────────────────────
    if name == "configure_network_mock":
        nm_action = str(arguments.get("action", "list"))
        if nm_action == "list":
            return [TextContent(type="text", text=json.dumps({"success": True, "rules": services.browser.list_mock_rules()}))]
        if nm_action == "clear":
            services.browser.clear_mock_rules()
            return [TextContent(type="text", text=json.dumps({"success": True}))]
        if nm_action == "add":
            pattern = str(arguments.get("pattern", ""))
            if not pattern:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "pattern required"}))]
            services.browser.add_mock_rule(
                pattern=pattern,
                status=int(arguments.get("status", 200)),
                body=arguments.get("body") or {},
            )
            return [TextContent(type="text", text=json.dumps({"success": True, "rules": services.browser.list_mock_rules()}))]
        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {nm_action}"}))]

    # ── check_target_url ─────────────────────────────────────────────────────
    if name == "check_target_url":
        from app.features.devserver import ensure_target_reachable
        url = str(arguments.get("url") or services.sandbox.get_session().target_url or "")
        if not url:
            return [TextContent(type="text", text=json.dumps({"reachable": False, "error": "No target URL configured"}))]
        result = await ensure_target_reachable(url, services.filesystem.workspace_dir)
        return [TextContent(type="text", text=json.dumps(result))]

    # ── computer_use ─────────────────────────────────────────────────────────
    if name == "computer_use":
        from app.features.computer_use import (
            HttpPolicy,
            clipboard_read,
            clipboard_write,
            http_request,
            notify,
        )
        cu_action = str(arguments.get("action", ""))

        if cu_action == "clipboard_read":
            text = clipboard_read()
            return [TextContent(type="text", text=json.dumps({"success": True, "text": text, "length": len(text)}))]

        if cu_action == "clipboard_write":
            text = str(arguments.get("text") or "")
            ok = clipboard_write(text)
            return [TextContent(type="text", text=json.dumps({"success": ok, "bytes_written": len(text.encode())}))]

        if cu_action == "notify":
            title = str(arguments.get("title") or "AgentDesk Agent")
            message = str(arguments.get("text") or "")
            ok = notify(title, message)
            return [TextContent(type="text", text=json.dumps({"success": ok}))]

        if cu_action == "http_request":
            url = str(arguments.get("url") or "")
            if not url:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "url required"}))]
            policy = HttpPolicy(
                allowed_domains=list(arguments.get("allowed_domains") or []),
                blocked_domains=list(arguments.get("blocked_domains") or []),
                allow_post=bool(arguments.get("allow_post", True)),
            )
            result = await http_request(
                method=str(arguments.get("method") or "GET"),
                url=url,
                headers=arguments.get("headers"),
                body=arguments.get("body"),
                policy=policy,
                timeout=float(arguments.get("timeout", 30)),
            )
            services.audit.record("http_request", {"url": url, "method": arguments.get("method", "GET"), "source": "mcp"})
            return [TextContent(type="text", text=json.dumps(result))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown computer_use action: {cu_action}"}))]

    # ── manage_session ────────────────────────────────────────────────────────
    if name == "manage_session":
        action = str(arguments.get("action", "info"))
        if action == "info":
            return [TextContent(type="text", text=json.dumps({"success": True, **services.session_manager.info()}))]
        if action == "list_checkpoints":
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "checkpoints": services.session_manager.list_checkpoints(),
            }))]
        if action == "checkpoint":
            cp_name = str(arguments.get("name") or "")
            if not cp_name:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "name required"}))]
            result = services.session_manager.checkpoint(cp_name)
            return [TextContent(type="text", text=json.dumps({"success": True, **result}))]
        if action == "restore":
            cp_name = str(arguments.get("name") or "")
            if not cp_name:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "name required"}))]
            try:
                result = services.session_manager.restore(cp_name)
                return [TextContent(type="text", text=json.dumps({"success": True, **result}))]
            except ValueError as exc:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": str(exc)}))]
        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {action}"}))]

    # ── assert_goal ───────────────────────────────────────────────────────────
    if name == "assert_goal":
        goal = str(arguments.get("goal", ""))
        if not goal:
            return [TextContent(type="text", text=json.dumps({"success": False, "error": "goal required"}))]
        url = str(arguments.get("url") or services.sandbox.get_session().target_url or "")
        if not url:
            return [TextContent(type="text", text=json.dumps({"success": False, "error": "url required (or configure --target-url)"}))]
        result = await services.goal_checker.check(
            goal=goal,
            browser=services.browser,
            url=url,
            selector=arguments.get("selector"),
            contains_text=arguments.get("contains_text"),
            js_expression=arguments.get("js_expression"),
            url_contains=arguments.get("url_contains"),
        )
        services.audit.record("assert_goal", {
            "goal": goal,
            "passed": result.passed,
            "evidence": result.evidence,
            "url": result.url,
            "source": "mcp",
        })
        out = result.to_dict()
        contents: list[TextContent | ImageContent] = [TextContent(type="text", text=json.dumps(out))]
        if result.screenshot:
            contents.append(ImageContent(
                type="image",
                data=result.screenshot.split(",", 1)[-1],
                mimeType="image/png",
            ))
        return contents

    # ── agent_memory ──────────────────────────────────────────────────────────
    if name == "agent_memory":
        mem_action = str(arguments.get("action", "list"))
        key = arguments.get("key")

        if mem_action == "set":
            if not key:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "key required"}))]
            services.memory.set(str(key), arguments.get("value"), ttl=arguments.get("ttl"))
            return [TextContent(type="text", text=json.dumps({"success": True, "key": key}))]

        if mem_action == "get":
            if not key:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "key required"}))]
            value = services.memory.get(str(key))
            return [TextContent(type="text", text=json.dumps({"success": True, "key": key, "value": value}))]

        if mem_action == "delete":
            if not key:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "key required"}))]
            existed = services.memory.delete(str(key))
            return [TextContent(type="text", text=json.dumps({"success": True, "deleted": existed}))]

        if mem_action == "list":
            prefix = str(arguments.get("prefix") or "")
            items = services.memory.list(prefix=prefix)
            return [TextContent(type="text", text=json.dumps({"success": True, "count": len(items), "items": items}))]

        if mem_action == "append":
            if not key:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "key required"}))]
            new_len = services.memory.append(str(key), arguments.get("value"), max_length=int(arguments.get("max_length", 100)))
            return [TextContent(type="text", text=json.dumps({"success": True, "key": key, "length": new_len}))]

        if mem_action == "clear":
            prefix = str(arguments.get("prefix") or "")
            deleted = services.memory.clear(prefix=prefix)
            return [TextContent(type="text", text=json.dumps({"success": True, "deleted": deleted}))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {mem_action}"}))]

    # ── generate_report ───────────────────────────────────────────────────────
    if name == "generate_report":
        from pathlib import Path as _Path
        from app.features.session_report import generate as _generate_report

        target_sid = arguments.get("session_id") or services.session_manager.info().get("session_id", "")
        agentdesk_dir = services.filesystem.workspace_dir / ".agentdesk"
        session_dir = agentdesk_dir / "sessions" / str(target_sid)
        session_dir.mkdir(parents=True, exist_ok=True)

        try:
            summary = _generate_report(session_dir=session_dir, workspace_dir=services.filesystem.workspace_dir)
            report_path = session_dir / "report.html"
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "report_path": str(report_path),
                "summary": summary,
            }))]
        except Exception as exc:
            return [TextContent(type="text", text=json.dumps({"success": False, "error": str(exc)}))]

    # ── configure_mock_scenario ───────────────────────────────────────────────
    if name == "configure_mock_scenario":
        ms_action = str(arguments.get("action", "status"))

        if ms_action == "status":
            return [TextContent(type="text", text=json.dumps({"success": True, **services.mocking.get_scenario_info()}))]

        if ms_action == "enable":
            state = services.mocking.set_enabled(True)
            return [TextContent(type="text", text=json.dumps({"success": True, "enabled": state.enabled, "scenario": state.scenario}))]

        if ms_action == "disable":
            state = services.mocking.set_enabled(False)
            return [TextContent(type="text", text=json.dumps({"success": True, "enabled": state.enabled}))]

        if ms_action == "set_scenario":
            scenario = str(arguments.get("scenario") or "success")
            custom_bodies: dict = arguments.get("custom_bodies") or {}
            try:
                # Convert dict values to JSON strings for set_scenario kwargs
                kwargs = {k: json.dumps(v) if not isinstance(v, str) else v for k, v in custom_bodies.items()}
                state = services.mocking.set_scenario(scenario, **kwargs)
                return [TextContent(type="text", text=json.dumps({
                    "success": True,
                    "scenario": state.scenario,
                    "custom_overrides": list(state.custom_overrides.keys()),
                }))]
            except ValueError as exc:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": str(exc)}))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {ms_action}"}))]

    # ── diff_workspace ────────────────────────────────────────────────────────
    if name == "diff_workspace":
        import subprocess
        base = str(arguments.get("base") or "HEAD")
        staged = bool(arguments.get("staged", False))
        path_filter = arguments.get("path_filter")
        workspace = services.filesystem.workspace_dir

        try:
            # Get list of changed files
            stat_cmd = ["git", "diff", "--name-status"]
            if staged:
                stat_cmd.append("--cached")
            stat_cmd.append(base)
            if path_filter:
                stat_cmd += ["--", path_filter]

            stat_r = subprocess.run(stat_cmd, cwd=workspace, capture_output=True, text=True, timeout=15)

            if stat_r.returncode != 0:
                # Try diff against working tree when not a git repo or no commits
                stat_r = subprocess.run(
                    ["git", "status", "--short"],
                    cwd=workspace, capture_output=True, text=True, timeout=15
                )
                return [TextContent(type="text", text=json.dumps({
                    "success": True, "base": base, "files": [],
                    "raw_status": stat_r.stdout, "note": "git diff unavailable — showing git status"
                }))]

            files = []
            for line in stat_r.stdout.strip().splitlines():
                parts = line.split("\t", 1)
                if len(parts) == 2:
                    status_code, filepath = parts[0].strip(), parts[1].strip()
                    status_map = {"M": "modified", "A": "added", "D": "deleted", "R": "renamed", "C": "copied"}
                    files.append({"path": filepath, "status": status_map.get(status_code[0], status_code)})

            # Get unified diff (max 200 lines)
            diff_cmd = ["git", "diff"]
            if staged:
                diff_cmd.append("--cached")
            diff_cmd += [base, "--unified=3", "--stat"]
            if path_filter:
                diff_cmd += ["--", path_filter]

            diff_r = subprocess.run(diff_cmd, cwd=workspace, capture_output=True, text=True, timeout=15)
            diff_text = "\n".join(diff_r.stdout.splitlines()[:300])

            services.audit.record("diff_workspace", {"base": base, "files_changed": len(files), "source": "mcp"})
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "base": base,
                "files_changed": len(files),
                "files": files,
                "diff": diff_text,
            }))]
        except Exception as exc:
            return [TextContent(type="text", text=json.dumps({"success": False, "error": str(exc)}))]

    # ── run_tests ─────────────────────────────────────────────────────────────
    if name == "run_tests":
        result = await services.test_runner.run(
            framework=str(arguments.get("framework") or "auto"),
            pattern=arguments.get("pattern"),
            timeout=int(arguments.get("timeout") or 120),
        )
        services.audit.record("run_tests", {
            "framework": result.get("framework"),
            "passed": result.get("passed", 0),
            "failed": result.get("failed", 0),
            "source": "mcp",
        })
        return [TextContent(type="text", text=json.dumps({"success": True, **result}))]

    # ── manage_cassettes ──────────────────────────────────────────────────────
    if name == "manage_cassettes":
        cs_action = str(arguments.get("action", "stats"))
        record_mode_key = "_cassette_record_mode"
        replay_mode_key = "_cassette_replay_mode"

        if cs_action == "stats":
            return [TextContent(type="text", text=json.dumps({"success": True, **services.cassettes.stats()}))]

        if cs_action == "list":
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "cassettes": services.cassettes.list(service=arguments.get("service")),
            }))]

        if cs_action == "delete":
            cid = str(arguments.get("cassette_id") or "")
            if not cid:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "cassette_id required"}))]
            deleted = services.cassettes.delete(cid)
            return [TextContent(type="text", text=json.dumps({"success": deleted}))]

        if cs_action == "clear":
            count = services.cassettes.clear(service=arguments.get("service"))
            return [TextContent(type="text", text=json.dumps({"success": True, "deleted": count}))]

        if cs_action == "enable_record":
            os.environ["AGENTDESK_RECORD_MODE"] = "true"
            return [TextContent(type="text", text=json.dumps({"success": True, "record_mode": True,
                "note": "Real API calls will be recorded to cassettes. Requires real API keys in app.)"}))]

        if cs_action == "disable_record":
            os.environ.pop("AGENTDESK_RECORD_MODE", None)
            return [TextContent(type="text", text=json.dumps({"success": True, "record_mode": False}))]

        if cs_action == "enable_replay":
            os.environ["AGENTDESK_CASSETTE_MODE"] = "true"
            return [TextContent(type="text", text=json.dumps({"success": True, "cassette_mode": True}))]

        if cs_action == "disable_replay":
            os.environ.pop("AGENTDESK_CASSETTE_MODE", None)
            return [TextContent(type="text", text=json.dumps({"success": True, "cassette_mode": False}))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {cs_action}"}))]

    # ── get_project_context ───────────────────────────────────────────────────
    if name == "get_project_context":
        reindex = arguments.get("reindex", False)
        ctx = services.context
        if reindex or not ctx._data.get("codebase"):
            await ctx.index_codebase()
        full = ctx.get_full_context()
        return [TextContent(type="text", text=json.dumps(full, indent=2))]

    # ── set_agent_goal ────────────────────────────────────────────────────────
    if name == "set_agent_goal":
        goal = arguments.get("goal", "")
        context = arguments.get("context", "")
        services.context.set_goal(goal, context)
        return [TextContent(type="text", text=json.dumps({"ok": True, "goal": goal}))]

    # ── add_project_note ──────────────────────────────────────────────────────
    if name == "add_project_note":
        note = arguments.get("note", "")
        category = arguments.get("category", "general")
        services.context.add_note(note, category)
        return [TextContent(type="text", text=json.dumps({"ok": True, "note": note, "category": category}))]

    # ── scan_dev_servers ──────────────────────────────────────────────────────
    if name == "scan_dev_servers":
        auto_navigate = arguments.get("auto_navigate", True)
        servers = await services.port_scanner.scan()
        result = [
            {
                "port": s.port,
                "url": s.url,
                "framework": s.framework,
                "title": s.title,
                "status": s.status_code,
            }
            for s in servers
        ]
        if auto_navigate and servers:
            primary = servers[0]
            try:
                page = await services.browser._get_page()
                await page.goto(primary.url, wait_until="domcontentloaded", timeout=8000)
            except Exception:
                pass
        return [TextContent(type="text", text=json.dumps({
            "servers": result,
            "primary": result[0] if result else None,
            "count": len(result),
        }))]

    # ── wait_for_event ────────────────────────────────────────────────────────
    if name == "wait_for_event":
        wh_name = str(arguments.get("name") or "")
        if not wh_name:
            return [TextContent(type="text", text=json.dumps({"success": False, "error": "name required"}))]
        timeout = float(arguments.get("timeout") or 30.0)
        webhook_path = services.webhooks.register(wh_name)
        services.audit.record("wait_for_event", {"name": wh_name, "timeout": timeout, "source": "mcp"})
        event = await services.webhooks.wait_for_event(wh_name, timeout=timeout)
        if event is None:
            return [TextContent(type="text", text=json.dumps({
                "success": False, "timeout": True,
                "message": f"No event received on '{wh_name}' within {timeout}s",
                "webhook_url": f"POST {webhook_path}",
            }))]
        return [TextContent(type="text", text=json.dumps({
            "success": True, "event": event, "webhook_url": f"POST {webhook_path}",
        }))]

    # ── sandbox_status ────────────────────────────────────────────────────────
    if name == "sandbox_status":
        res = services.resources.current()
        session = services.sandbox.get_session()
        snaps = services.snapshots.list_snapshots()
        mock_info = services.mocking.get_scenario_info()
        # Port scanner — use cached primary; skip slow re-scan
        primary_url = services.port_scanner.get_primary_url()
        return [TextContent(type="text", text=json.dumps({
            "success": True,
            "resources": {"cpu_percent": res.cpu, "ram_mb": res.ramMb},
            "session": {
                "id": session.id,
                "status": session.status,
                "project_dir": session.project_dir,
                "target_url": session.target_url,
            },
            "snapshots": {
                "total": len(snaps),
                "latest": snaps[-1].model_dump() if snaps else None,
            },
            "mocking": {
                "enabled": mock_info["enabled"],
                "scenario": mock_info["scenario"],
            },
            "primary_dev_url": primary_url,
        }))]

    # ── guardrail_policy ──────────────────────────────────────────────────────
    if name == "guardrail_policy":
        gp_action = str(arguments.get("action", "get"))

        if gp_action == "get":
            return [TextContent(type="text", text=json.dumps({"success": True, **services.guardrails.get_policy()}))]

        if gp_action == "add_rule":
            pattern = str(arguments.get("pattern") or "")
            if not pattern:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "pattern required"}))]
            try:
                added = services.guardrails.add_runtime_rule(pattern)
                return [TextContent(type="text", text=json.dumps({
                    "success": True,
                    "added": added,
                    "pattern": pattern,
                    "note": "Rule already existed" if not added else "Rule added (survives until restart)",
                }))]
            except Exception as exc:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Invalid regex: {exc}"}))]

        if gp_action == "remove_rule":
            pattern = str(arguments.get("pattern") or "")
            if not pattern:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "pattern required"}))]
            removed = services.guardrails.remove_runtime_rule(pattern)
            return [TextContent(type="text", text=json.dumps({"success": True, "removed": removed, "pattern": pattern}))]

        if gp_action == "check":
            command = str(arguments.get("command") or "")
            if not command:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "command required"}))]
            result = services.guardrails.check(command)
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "command": command,
                "blocked": result.blocked,
                "reason": result.reason,
                "policy_source": result.policy_source,
            }))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {gp_action}"}))]

    # ── log_stream ────────────────────────────────────────────────────────────
    if name == "log_stream":
        sid = str(arguments.get("session_id") or services.session_manager.info().get("session_id", ""))
        event_type = arguments.get("event_type")
        pattern = arguments.get("pattern")
        limit = min(int(arguments.get("limit") or 50), 200)
        events = event_bus.get_recent_events(
            session_id=sid,
            event_type=event_type,
            pattern=pattern,
            limit=limit,
        )
        return [TextContent(type="text", text=json.dumps({
            "success": True,
            "session_id": sid,
            "count": len(events),
            "events": events,
        }))]

    # ── mock_api_manager ──────────────────────────────────────────────────────
    if name == "mock_api_manager":
        ma_action = str(arguments.get("action", "list"))

        if ma_action == "list":
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "endpoints": services.mocking.list_endpoints(),
            }))]

        if ma_action == "add":
            path = str(arguments.get("path") or "")
            if not path:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "path required"}))]
            key = services.mocking.add_endpoint(
                method=str(arguments.get("method") or "GET"),
                path=path,
                status=int(arguments.get("status") or 200),
                body=arguments.get("body"),
                delay_ms=int(arguments.get("delay_ms") or 0),
            )
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "key": key,
                "url": f"/v1/mock/custom{path if path.startswith('/') else '/' + path}",
                "note": "Endpoint immediately available",
            }))]

        if ma_action == "delete":
            key = str(arguments.get("key") or "")
            if not key:
                return [TextContent(type="text", text=json.dumps({"success": False, "error": "key required (format: METHOD:/path)"}))]
            deleted = services.mocking.delete_endpoint(key)
            return [TextContent(type="text", text=json.dumps({"success": deleted, "key": key}))]

        if ma_action == "clear":
            count = services.mocking.clear_endpoints()
            return [TextContent(type="text", text=json.dumps({"success": True, "deleted": count}))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {ma_action}"}))]

    # ── approval_gate ─────────────────────────────────────────────────────────
    if name == "approval_gate":
        ag_action = str(arguments.get("action", "request"))
        sid = str(arguments.get("session_id") or services.session_manager.info().get("session_id", ""))

        if ag_action == "request":
            message = str(arguments.get("message") or "Agent is requesting approval to proceed.")
            details = arguments.get("details") or {}
            timeout = int(arguments.get("timeout") or 120)
            import uuid as _uuid
            request_id = str(_uuid.uuid4())
            event = {
                "type": "AWAITING_APPROVAL",
                "message": message,
                "details": details,
            }
            services.audit.record("approval_requested", {
                "request_id": request_id,
                "message": message,
                "session_id": sid,
                "source": "mcp",
            })
            try:
                allowed = await event_bus.request_guardrail_approval(
                    session_id=sid,
                    event=event,
                    request_id=request_id,
                    timeout=timeout,
                )
            except TimeoutError:
                allowed = False
            services.audit.record("approval_resolved", {
                "request_id": request_id,
                "allowed": allowed,
                "session_id": sid,
                "source": "mcp",
            })
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "allowed": allowed,
                "request_id": request_id,
                "message": "Approved — proceed." if allowed else "Denied — stop and inform the user.",
            }))]

        if ag_action == "resolve":
            request_id = str(arguments.get("request_id") or "")
            allow = bool(arguments.get("allow", True))
            event_bus.resolve_guardrail(session_id=sid, allow=allow, request_id=request_id)
            return [TextContent(type="text", text=json.dumps({
                "success": True,
                "request_id": request_id,
                "resolved_as": "allowed" if allow else "denied",
            }))]

        return [TextContent(type="text", text=json.dumps({"success": False, "error": f"Unknown action: {ag_action}"}))]

    return [TextContent(type="text", text=f"Unknown AgentDesk MCP tool: {name}")]
