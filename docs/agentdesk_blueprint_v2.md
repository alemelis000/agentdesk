# AgentDesk — Technical Blueprint v2.0
> Complete engineering specification for local-first AI sandbox infrastructure.
> Ready to feed into Cursor / Claude Code for assisted development.

> Current implementation note: AgentDesk has moved to a host-first, MCP-first local runtime.
> Docker sandbox sections in this blueprint are retained as historical design context, not as the active local mode.

---

## Table of Contents

1. [Product Tiers & Feature Matrix](#1-product-tiers--feature-matrix)
2. [Repository Structure](#2-repository-structure)
3. [Dependency Map — All OSS Repos to Import](#3-dependency-map--all-oss-repos-to-import)
4. [Architecture Deep-Dive](#4-architecture-deep-dive)
5. [Module Specifications](#5-module-specifications)
   - 5.1 CLI Entry Point
   - 5.2 MCP Server
   - 5.3 Sandbox Manager
   - 5.4 Time Travel Engine
   - 5.5 Session Relay
   - 5.6 Safe Mocking Engine
   - 5.7 Context Compression Pipeline
   - 5.8 Guardrails Engine
6. [Frontend Specification](#6-frontend-specification)
7. [Cloud Infrastructure](#7-cloud-infrastructure)
8. [Database Schema](#8-database-schema)
9. [API Reference](#9-api-reference)
10. [Docker & Deployment](#10-docker--deployment)
11. [Cursor Rules (.cursorrules)](#11-cursor-rules-cursorrules)
12. [Claude Code Configuration](#12-claude-code-configuration-claudemd)
13. [Development Prompt Sequence](#13-development-prompt-sequence)
14. [Environment Variables Reference](#14-environment-variables-reference)
15. [Testing Strategy](#15-testing-strategy)
16. [Security Model](#16-security-model)
17. [Monetization Hooks](#17-monetization-hooks)
18. [Launch Checklist](#18-launch-checklist)

---

## 1. Product Tiers & Feature Matrix

### Tier 1 — Local (Open Source, MIT License)

```bash
pip install agentdesk && agentdesk start
```

| Feature | Description |
|---|---|
| Docker sandbox | Isolated Ubuntu container per session |
| MCP auto-hook | Auto-configures Cursor and Claude Code on start |
| Web IDE | Monaco editor + file tree opens at localhost:3000 |
| Terminal streaming | Real-time stdout/stderr via xterm.js + WebSocket |
| Browser preview | Playwright headless renders app, streams screenshots |
| Agent vision | Screenshots base64-encoded and sent to LLM context |
| Time Travel | Git-based snapshots before destructive commands |
| Session sharing | Read-only share link via WebSocket relay |
| Safe Mocking | /etc/hosts hijack + internal mock API server |
| Guardrails | Command blacklist + policy file (agentdesk.toml) |
| Context compression | Log filtering + RepoMap tree-sitter summary |
| Ollama local AI | Optional local LLM support (air-gapped) |

### Tier 2 — Cloud (SaaS, Credit-based)

**Activation:** `agentdesk start --cloud`
**Billing:** Stripe subscriptions + pay-per-minute compute

Cloud-exclusive features (upsell triggers):

| Feature | Why It Requires Cloud |
|---|---|
| Persistent sessions | MicroVM suspend/resume requires server-side snapshots |
| Team live workspace | Multi-user relay needs authenticated server-side rooms |
| Full audit log export | Requires persistent DB + tamper-proof logging |
| SSO / SAML auth | Enterprise identity provider integration |
| VPC deployment | On-premise Docker Compose bundle with license key |
| GPU acceleration | Nvidia GPU pass-through for Ollama/vLLM |
| Resource dashboard | Cross-session metrics stored in TimeSeries DB |
| Credit tracking | Stripe Metered Billing + usage webhooks |
| Priority support SLA | Paid tier only |

---

## 2. Repository Structure

```
agentdesk/
│
├── packages/
│   ├── cli/                     # Python CLI (typer)
│   │   ├── agentdesk/
│   │   │   ├── __init__.py
│   │   │   ├── main.py          # typer app entry
│   │   │   ├── commands/
│   │   │   │   ├── start.py     # agentdesk start
│   │   │   │   ├── cloud.py     # agentdesk start --cloud
│   │   │   │   ├── login.py     # agentdesk login
│   │   │   │   └── stop.py
│   │   │   ├── hooks/
│   │   │   │   ├── cursor.py    # auto-configure Cursor mcp.json
│   │   │   │   ├── claude.py    # auto-configure ~/.claude.json
│   │   │   │   └── detector.py  # detect installed IDEs
│   │   │   └── config.py        # read/write ~/.agentdesk/config.json
│   │   ├── pyproject.toml
│   │   └── README.md
│   │
│   ├── backend/                 # FastAPI backend
│   │   ├── app/
│   │   │   ├── main.py          # FastAPI app + lifespan
│   │   │   ├── mcp_server.py    # MCP server (stdio + SSE)
│   │   │   ├── sandbox/
│   │   │   │   ├── manager.py   # docker-py lifecycle
│   │   │   │   ├── executor.py  # streaming command runner
│   │   │   │   ├── filesystem.py
│   │   │   │   └── browser.py   # Playwright controller
│   │   │   ├── features/
│   │   │   │   ├── snapshots.py # Time Travel git engine
│   │   │   │   ├── relay.py     # WebSocket relay rooms
│   │   │   │   ├── mocking.py   # Safe mock server
│   │   │   │   ├── guardrails.py
│   │   │   │   └── compression.py # LLMLingua + RepoMap
│   │   │   ├── cloud/
│   │   │   │   ├── auth.py      # Clerk JWT validation
│   │   │   │   ├── billing.py   # Stripe webhooks + credit check
│   │   │   │   └── microvm.py   # gVisor/Firecracker provisioner
│   │   │   ├── db/
│   │   │   │   ├── models.py    # SQLModel / SQLAlchemy
│   │   │   │   └── redis.py     # Redis client + pub/sub
│   │   │   └── ws/
│   │   │       └── events.py    # WebSocket event bus
│   │   ├── requirements.txt
│   │   └── Dockerfile
│   │
│   └── frontend/                # React + Vite + TypeScript
│       ├── src/
│       │   ├── components/
│       │   │   ├── FileTree.tsx
│       │   │   ├── MonacoEditor.tsx
│       │   │   ├── Terminal.tsx
│       │   │   ├── BrowserPreview.tsx
│       │   │   ├── Timeline.tsx
│       │   │   ├── GuardrailModal.tsx
│       │   │   ├── ResourceBar.tsx
│       │   │   └── CloudBanner.tsx
│       │   ├── hooks/
│       │   │   ├── useSandboxWS.ts  # WebSocket connection
│       │   │   ├── useFileTree.ts
│       │   │   └── useTimeline.ts
│       │   ├── store/
│       │   │   └── sandbox.ts   # Zustand store
│       │   ├── App.tsx
│       │   └── main.tsx
│       ├── index.html
│       ├── vite.config.ts
│       ├── tailwind.config.ts
│       └── package.json
│
├── sandbox-image/               # Custom Docker image for sandboxes
│   ├── Dockerfile
│   ├── install.sh               # Node, Python, Playwright, Git, etc.
│   └── mock-server/
│       ├── server.js            # Express mock API server
│       └── responses/           # Pre-canned JSON responses
│
├── docker-compose.yml           # Enterprise self-hosted bundle
├── docker-compose.dev.yml       # Local development
├── agentdesk.toml               # Default policy file (user-editable)
├── .cursorrules                 # Cursor AI rules for this project
├── CLAUDE.md                    # Claude Code project context
├── .env.example
└── README.md
```

---

## 3. Dependency Map — All OSS Repos to Import

### 3.1 Python Backend

| Package | GitHub | Purpose | Version |
|---|---|---|---|
| `fastapi` | tiangolo/fastapi | Web framework + WebSocket | `^0.111` |
| `uvicorn[standard]` | encode/uvicorn | ASGI server | `^0.30` |
| `mcp` | modelcontextprotocol/python-sdk | MCP server implementation | `^1.0` |
| `docker` | docker/docker-py | Docker container lifecycle | `^7.0` |
| `playwright` | microsoft/playwright-python | Headless browser control | `^1.45` |
| `typer` | tiangolo/typer | CLI framework | `^0.12` |
| `rich` | Textualize/rich | Beautiful terminal output | `^13.0` |
| `redis` | redis/redis-py | Cache + pub/sub | `^5.0` |
| `sqlmodel` | tiangolo/sqlmodel | ORM (SQLite/PostgreSQL) | `^0.0.19` |
| `pydantic-settings` | pydantic/pydantic-settings | Config from env vars | `^2.0` |
| `httpx` | encode/httpx | Async HTTP client (Stripe, Clerk) | `^0.27` |
| `stripe` | stripe/stripe-python | Billing & webhooks | `^10.0` |
| `python-jose` | mpdavis/python-jose | JWT validation (Clerk) | `^3.3` |
| `aiofiles` | Tinche/aiofiles | Async file I/O | `^24.0` |
| `tree-sitter` | tree-sitter/py-tree-sitter | Code structure parsing (RepoMap) | `^0.23` |
| `llmlingua` | microsoft/LLMLingua | Prompt/log compression | `^0.2` |
| `watchdog` | gorakhargosh/watchdog | File system event watcher | `^4.0` |
| `psutil` | giampaolo/psutil | CPU/RAM monitoring | `^6.0` |
| `tomli` | hukkin/tomli | Parse agentdesk.toml policy | `^2.0` |
| `gitpython` | gitpython-developers/GitPython | Git snapshot operations | `^3.1` |

### 3.2 Node.js Frontend

| Package | GitHub | Purpose | Version |
|---|---|---|---|
| `react` + `react-dom` | facebook/react | UI framework | `^18.3` |
| `vite` | vitejs/vite | Build tool + dev server | `^5.3` |
| `typescript` | microsoft/TypeScript | Type safety | `^5.5` |
| `tailwindcss` | tailwindlabs/tailwindcss | Utility CSS | `^3.4` |
| `@monaco-editor/react` | suren-atoyan/monaco-react | Code editor component | `^4.6` |
| `xterm` | xtermjs/xterm.js | Terminal emulator | `^5.3` |
| `xterm-addon-attach` | xtermjs/xterm.js | WS stream attach | `^0.9` |
| `xterm-addon-fit` | xtermjs/xterm.js | Auto-resize terminal | `^0.10` |
| `xterm-addon-web-links` | xtermjs/xterm.js | Clickable links | `^0.11` |
| `zustand` | pmndrs/zustand | State management | `^4.5` |
| `@tabler/icons-react` | tabler/tabler-icons | Icon set | `^3.0` |
| `react-resizable-panels` | bvaughn/react-resizable-panels | Draggable panel layout | `^2.1` |
| `framer-motion` | framer/motion | Animations (timeline, modals) | `^11.0` |
| `react-hotkeys-hook` | JohannesKlauss/react-hotkeys-hook | Keyboard shortcuts | `^4.5` |
| `swr` | vercel/swr | Data fetching + revalidation | `^2.2` |
| `dayjs` | iamkun/dayjs | Timestamp formatting | `^1.11` |
| `clsx` | lukeed/clsx | Conditional className | `^2.1` |

### 3.3 Sandbox Docker Image

| Tool | Source | Purpose |
|---|---|---|
| `ubuntu:22.04` | docker.io/ubuntu | Base image |
| Node.js 20 LTS | nodesource/distributions | JS runtime |
| Python 3.11 | deadsnakes PPA | Python runtime |
| Git 2.x | apt | Snapshot engine |
| Playwright + Chromium | microsoft/playwright | Browser automation |
| `curl`, `wget`, `jq` | apt | Utility tools |
| gVisor (`runsc`) | google/gvisor | Kernel isolation (cloud) |
| Ollama | ollama/ollama | Local LLM runtime |
| `frp` client | fatedier/frp | Reverse tunnel (share link) |

### 3.4 Infrastructure / Cloud

| Tool | GitHub | Purpose |
|---|---|---|
| Supabase | supabase/supabase | PostgreSQL + auth + realtime |
| Clerk | clerkinc/javascript | SSO / SAML / OAuth |
| Redis Stack | redis/redis-stack | Cache + TimeSeries + Pub/Sub |
| Firecracker | firecracker-microvm/firecracker | MicroVM runtime (v2) |
| gVisor | google/gvisor | Container kernel sandbox (v1) |
| Tailscale | tailscale/tailscale | Mesh VPN for enterprise |
| Caddy | caddyserver/caddy | Reverse proxy + TLS |
| Prometheus | prometheus/prometheus | Metrics collection |
| Grafana | grafana/grafana | Metrics dashboard |

---

## 4. Architecture Deep-Dive

### 4.1 Full System Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│  DEVELOPER MACHINE                                              │
│                                                                 │
│  ┌─────────────────┐    ┌──────────────────────────────────┐   │
│  │  Cursor / VS    │    │  Terminal                        │   │
│  │  Claude Code    │    │  $ agentdesk start               │   │
│  │                 │    │                                  │   │
│  │  [MCP Client]   │    │  → opens localhost:3000          │   │
│  └────────┬────────┘    └──────────────────────────────────┘   │
│           │ JSON-RPC MCP (stdio / SSE)                         │
│           ▼                                                     │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  AGENTDESK BACKEND  (FastAPI :8080)                      │  │
│  │                                                          │  │
│  │  MCP Layer          Core Features         Cloud Layer    │  │
│  │  ──────────         ─────────────         ───────────    │  │
│  │  tools/list    →    Guardrails Engine     Auth (Clerk)   │  │
│  │  tools/call    →    Snapshot Manager      Billing Check  │  │
│  │  resources     →    Relay Broker          VM Provisioner │  │
│  │                     Context Compressor                   │  │
│  │                     Mock Interceptor                     │  │
│  └──────┬──────────────────────────────┬───────────────────┘  │
│         │ docker socket                 │ WebSocket :8080/ws   │
│         ▼                               ▼                      │
│  ┌──────────────┐            ┌──────────────────────────────┐  │
│  │  SANDBOX     │            │  FRONTEND (React :3000)      │  │
│  │  CONTAINER   │            │                              │  │
│  │              │  ←events── │  FileTree  │  Monaco Editor  │  │
│  │  /workspace  │            │  xterm.js  │  BrowserPreview │  │
│  │  Node/Python │  ←cmds──── │  Timeline  │  GuardrailModal │  │
│  │  Playwright  │            │  StatusBar │  CloudBanner    │  │
│  │  Git repo    │            └──────────────────────────────┘  │
│  └──────────────┘                                              │
└─────────────────────────────────────────────────────────────────┘
           │ (optional)
           ▼
┌──────────────────────────────────────────────────────────────┐
│  AGENTDESK CLOUD  (api.agentdesk.dev)                        │
│  Control Plane: FastAPI + Supabase + Redis + Stripe          │
│  Data Plane: MicroVMs (Firecracker/gVisor) on Hetzner        │
│  Relay: wss://relay.agentdesk.dev                            │
└──────────────────────────────────────────────────────────────┘
```

### 4.2 MCP Communication Protocol

```
Cursor/Claude Code                    AgentDesk MCP Server
─────────────────                     ──────────────────────

→ initialize request
                     ← initialize response (capabilities)

→ tools/list
                     ← [{name: "execute_command", ...},
                         {name: "read_write_file", ...},
                         {name: "view_browser_state", ...}]

→ tools/call {name: "execute_command", arguments: {command: "npm test"}}
                     ← (guardrail check)
                     ← (git snapshot)
                     ← (execute in container)
                     ← result {stdout: "...", exit_code: 0, ...}
                     ← (emit WS event to frontend)

→ tools/call {name: "view_browser_state", arguments: {url: "http://localhost:3000"}}
                     ← (Playwright screenshot)
                     ← result {screenshot_b64: "...", dom_summary: "..."}
                     ← (stream screenshot to frontend via WS)
```

### 4.3 WebSocket Event Bus

All frontend components subscribe to a single WebSocket connection. Events are discriminated by `type`:

```typescript
// Emitted by backend → received by frontend
type SandboxEvent =
  | { type: 'TERMINAL_OUTPUT';    data: string; stream: 'stdout' | 'stderr' }
  | { type: 'FILE_CHANGED';       path: string; content: string; op: 'create' | 'update' | 'delete' }
  | { type: 'FILE_TREE_UPDATED';  tree: FileNode[] }
  | { type: 'SCREENSHOT';         data: string; url: string; timestamp: number }
  | { type: 'SNAPSHOT_CREATED';   hash: string; label: string; ts: number; command: string }
  | { type: 'SNAPSHOT_ROLLBACK';  hash: string }
  | { type: 'GUARDRAIL_BLOCKED';  command: string; reason: string; policy: string }
  | { type: 'MOCK_INTERCEPTED';   domain: string; path: string; method: string }
  | { type: 'RESOURCE_UPDATE';    cpu: number; ram_mb: number; credits_remaining?: number }
  | { type: 'SESSION_EXPIRED' }
  | { type: 'RELAY_PEER_JOINED';  peer_id: string; read_only: boolean }
  | { type: 'RELAY_PEER_LEFT';    peer_id: string }

// Sent by frontend → received by backend
type FrontendCommand =
  | { type: 'GUARDRAIL_RESPONSE'; allow: boolean }
  | { type: 'ROLLBACK_REQUEST';   hash: string }
  | { type: 'TOGGLE_MOCKING';     enabled: boolean }
  | { type: 'FILE_EDIT';          path: string; content: string }
  | { type: 'TERMINAL_INPUT';     data: string }
```

---

## 5. Module Specifications

### 5.1 CLI Entry Point (`packages/cli/agentdesk/main.py`)

```python
# Full implementation spec for Cursor/Claude Code

import typer, json, os, signal, webbrowser, subprocess, platform
from pathlib import Path
from rich.console import Console
from rich.progress import Progress

app = typer.Typer(name="agentdesk", help="AI agent sandbox infrastructure")
console = Console()

@app.command()
def start(
    cloud: bool = typer.Option(False, "--cloud", help="Use cloud MicroVM"),
    port: int = typer.Option(3000, "--port", help="Frontend port"),
    no_open: bool = typer.Option(False, "--no-open", help="Don't open browser"),
    project: Path = typer.Option(".", "--project", help="Project directory")
):
    """Start AgentDesk sandbox for current project."""
    
    if cloud:
        _start_cloud(port, project, no_open)
    else:
        _start_local(port, project, no_open)

def _start_local(port, project, no_open):
    # 1. Check Docker is running
    # 2. Pull sandbox image if needed
    # 3. Start FastAPI backend (subprocess, saves PID to ~/.agentdesk/local.pid)
    # 4. Wait for backend health check (GET /health)
    # 5. Auto-hook IDEs
    # 6. Print startup message with URL
    # 7. Open browser
    # 8. Block until SIGINT
    # 9. On SIGINT: restore IDE configs, kill backend, remove container
    pass

def _start_cloud(port, project, no_open):
    # 1. Load ~/.agentdesk/config.json, get auth token
    # 2. POST /v1/sandboxes to cloud API
    # 3. Receive {sandbox_id, web_url, mcp_endpoint, auth_token}
    # 4. Auto-hook IDEs with cloud MCP endpoint
    # 5. Open browser at web_url
    # 6. Block until SIGINT
    # 7. On SIGINT: DELETE /v1/sandboxes/{id}, restore IDE configs
    pass

def _auto_hook_ides(mcp_config: dict):
    """Detect and configure all installed IDE clients."""
    hooks = {
        "claude": _hook_claude_code,
        "cursor": _hook_cursor,
    }
    for name, hook_fn in hooks.items():
        try:
            hook_fn(mcp_config)
            console.print(f"  ✓ {name} configured", style="green")
        except FileNotFoundError:
            pass  # IDE not installed, skip silently

def _hook_claude_code(config: dict):
    claude_config = Path.home() / ".claude.json"
    # Read existing, merge mcpServers, write back
    # Backup original to ~/.agentdesk/backups/claude.json.bak

def _hook_cursor(config: dict):
    # macOS: ~/Library/Application Support/Cursor/User/globalStorage/...
    # Linux: ~/.config/Cursor/User/globalStorage/...
    # Windows: %APPDATA%\Cursor\User\globalStorage\...
    cursor_config = _get_cursor_mcp_path()
    # Read existing, merge mcpServers, write back
```

### 5.2 MCP Server (`packages/backend/app/mcp_server.py`)

```python
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.server.sse import SseServerTransport
from mcp.types import Tool, TextContent, ImageContent

server = Server("agentdesk")

@server.list_tools()
async def list_tools():
    return [
        Tool(
            name="execute_command",
            description="Execute a shell command inside the isolated sandbox. Returns stdout, stderr, exit code.",
            inputSchema={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Bash command to run"},
                    "timeout": {"type": "integer", "default": 30, "description": "Max seconds to wait"},
                    "workdir": {"type": "string", "default": "/workspace"}
                },
                "required": ["command"]
            }
        ),
        Tool(
            name="read_write_file",
            description="Read, write, list, or delete files inside the sandbox workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "action": {"type": "string", "enum": ["read", "write", "list", "delete", "exists"]},
                    "content": {"type": "string", "description": "Required for 'write' action"},
                    "encoding": {"type": "string", "default": "utf-8"}
                },
                "required": ["path", "action"]
            }
        ),
        Tool(
            name="view_browser_state",
            description="Control the sandbox browser. Navigate to a URL, take a screenshot, click, or type. Returns base64 screenshot for visual analysis.",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "action": {"type": "string", "enum": ["screenshot", "navigate", "click", "type", "scroll"]},
                    "selector": {"type": "string", "description": "CSS selector for click/type actions"},
                    "text": {"type": "string", "description": "Text to type"},
                    "full_page": {"type": "boolean", "default": True}
                },
                "required": ["url", "action"]
            }
        )
    ]

@server.call_tool()
async def call_tool(name: str, arguments: dict):
    
    # --- GUARDRAIL CHECK (always first) ---
    if name == "execute_command":
        result = await guardrails.check(arguments["command"])
        if result.blocked:
            await event_bus.emit("GUARDRAIL_BLOCKED", {
                "command": arguments["command"],
                "reason": result.reason
            })
            await event_bus.wait_for_human_approval()  # blocks until frontend responds
            if not event_bus.last_approval:
                return [TextContent(type="text", text=f"Command blocked by guardrail: {result.reason}")]
    
    # --- SNAPSHOT BEFORE WRITE OPERATIONS ---
    if name in ("execute_command", "read_write_file") and arguments.get("action") != "read":
        await snapshot_manager.create_snapshot(label=f"before: {arguments.get('command', arguments.get('path', 'op'))}")
    
    # --- EXECUTE ---
    match name:
        case "execute_command":
            return await _execute_command(arguments)
        case "read_write_file":
            return await _read_write_file(arguments)
        case "view_browser_state":
            return await _view_browser_state(arguments)
```

### 5.3 Sandbox Manager (`packages/backend/app/sandbox/manager.py`)

```python
import docker, asyncio, uuid
from dataclasses import dataclass

SANDBOX_IMAGE = "agentdesk/sandbox:latest"

@dataclass
class SandboxSession:
    id: str
    container_id: str
    status: str  # "running" | "idle" | "suspended" | "destroyed"
    project_dir: str
    last_active: float

class SandboxManager:
    def __init__(self):
        self.client = docker.from_env()
        self.sessions: dict[str, SandboxSession] = {}
    
    async def create(self, session_id: str, project_path: str) -> SandboxSession:
        container = self.client.containers.run(
            SANDBOX_IMAGE,
            detach=True,
            remove=True,
            name=f"agentdesk_{session_id}",
            volumes={
                project_path: {"bind": "/workspace", "mode": "rw"}
            },
            network_mode="bridge",
            # Resource limits
            mem_limit="4g",
            nano_cpus=2_000_000_000,  # 2 CPUs
            # Security
            cap_drop=["ALL"],
            cap_add=["NET_BIND_SERVICE"],
            security_opt=["no-new-privileges:true"],
            # Environment
            environment={
                "TERM": "xterm-256color",
                "HOME": "/root",
                "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
            }
        )
        session = SandboxSession(
            id=session_id,
            container_id=container.id,
            status="running",
            project_dir=project_path,
            last_active=time.time()
        )
        self.sessions[session_id] = session
        # Initialize git repo in workspace
        await self.execute(session_id, "cd /workspace && git init -q && git add -A && git commit -q -m 'agentdesk:init'")
        return session
    
    async def execute(self, session_id: str, command: str, timeout: int = 30) -> AsyncGenerator[str, None]:
        """Stream command output from container."""
        container = self._get_container(session_id)
        exec_id = container.exec_run(
            cmd=["bash", "-c", command],
            stream=True,
            demux=True,
            workdir="/workspace"
        )
        async for stdout, stderr in self._stream_exec(exec_id):
            if stdout:
                yield {"stream": "stdout", "data": stdout.decode("utf-8", errors="replace")}
            if stderr:
                yield {"stream": "stderr", "data": stderr.decode("utf-8", errors="replace")}
    
    async def get_resource_usage(self, session_id: str) -> dict:
        """Read CPU and RAM from Docker stats API."""
        container = self._get_container(session_id)
        stats = container.stats(stream=False)
        cpu_delta = stats["cpu_stats"]["cpu_usage"]["total_usage"] - stats["precpu_stats"]["cpu_usage"]["total_usage"]
        sys_delta = stats["cpu_stats"]["system_cpu_usage"] - stats["precpu_stats"]["system_cpu_usage"]
        cpu_pct = (cpu_delta / sys_delta) * 100 if sys_delta > 0 else 0
        ram_mb = stats["memory_stats"]["usage"] / 1024 / 1024
        return {"cpu_pct": round(cpu_pct, 1), "ram_mb": round(ram_mb, 0)}
```

### 5.4 Time Travel Engine (`packages/backend/app/features/snapshots.py`)

```python
import hashlib, time
from gitpython import Repo

SNAPSHOT_MSG_PREFIX = "agentdesk:snap:"

class SnapshotManager:
    
    async def create_snapshot(self, session_id: str, label: str) -> str:
        """Create a git commit snapshot before a potentially destructive command."""
        sandbox = sandbox_manager.get(session_id)
        
        # Run inside container
        output = await sandbox_manager.execute_sync(
            session_id,
            f'cd /workspace && git add -A && git commit -m "{SNAPSHOT_MSG_PREFIX}{label}:{int(time.time())}" --allow-empty'
        )
        # Parse commit hash from output
        hash_match = re.search(r'\[.*? ([a-f0-9]+)\]', output)
        if hash_match:
            snap_hash = hash_match.group(1)
            # Persist to DB
            await db.snapshots.insert({
                "session_id": session_id,
                "hash": snap_hash,
                "label": label,
                "timestamp": time.time()
            })
            # Notify frontend
            await event_bus.emit(session_id, "SNAPSHOT_CREATED", {
                "hash": snap_hash, "label": label, "ts": time.time()
            })
            return snap_hash
    
    async def rollback(self, session_id: str, hash: str) -> bool:
        """Roll back workspace to a snapshot."""
        await sandbox_manager.execute_sync(
            session_id,
            f"cd /workspace && git reset --hard {hash} && git clean -fd"
        )
        # Notify frontend to refresh file tree and editor
        tree = await filesystem.get_tree(session_id)
        await event_bus.emit(session_id, "FILE_TREE_UPDATED", {"tree": tree})
        await event_bus.emit(session_id, "SNAPSHOT_ROLLBACK", {"hash": hash})
        return True
    
    async def list_snapshots(self, session_id: str) -> list[dict]:
        return await db.snapshots.query("session_id = ?", [session_id])
```

### 5.5 Session Relay (`packages/backend/app/features/relay.py`)

```python
from fastapi import WebSocket
import redis.asyncio as redis

class RelayRoom:
    def __init__(self, room_id: str, host_ws: WebSocket):
        self.room_id = room_id
        self.host_ws = host_ws
        self.clients: dict[str, WebSocket] = {}   # peer_id → WebSocket
        self.write_access: set[str] = set()       # peer_ids with write permission
    
    async def broadcast(self, event: dict, exclude_peer: str = None):
        """Send event to all connected clients in this room."""
        for peer_id, ws in self.clients.items():
            if peer_id != exclude_peer:
                try:
                    await ws.send_json(event)
                except:
                    del self.clients[peer_id]

class SessionRelay:
    def __init__(self, redis_client):
        self.redis = redis_client
        self.rooms: dict[str, RelayRoom] = {}
    
    async def create_share_link(self, session_id: str, host_ws: WebSocket, write_access: bool = False) -> str:
        room_id = secrets.token_urlsafe(12)
        self.rooms[room_id] = RelayRoom(room_id, host_ws)
        
        # Store in Redis with 24h TTL
        await self.redis.setex(f"relay:room:{room_id}", 86400, json.dumps({
            "session_id": session_id,
            "write_access": write_access,
            "created_at": time.time()
        }))
        return f"https://share.agentdesk.dev/{room_id}"
    
    async def join_room(self, room_id: str, peer_ws: WebSocket) -> RelayRoom:
        room_meta = await self.redis.get(f"relay:room:{room_id}")
        if not room_meta:
            raise HTTPException(404, "Room not found or expired")
        
        room = self.rooms.get(room_id)
        if not room:
            raise HTTPException(410, "Host disconnected")
        
        peer_id = secrets.token_hex(8)
        room.clients[peer_id] = peer_ws
        await room.host_ws.send_json({"type": "RELAY_PEER_JOINED", "peer_id": peer_id})
        return room, peer_id
```

### 5.6 Safe Mocking Engine (`packages/backend/app/features/mocking.py`)

```python
MOCK_DOMAINS = {
    "api.openai.com": [
        {
            "method": "POST", "path": "/v1/chat/completions",
            "response": {"id": "mock-chatcmpl-000", "object": "chat.completion",
                         "choices": [{"message": {"role": "assistant", "content": "Mock response from OpenAI"}}]}
        }
    ],
    "api.anthropic.com": [...],
    "api.stripe.com": [
        {"method": "POST", "path": "/v1/charges",
         "response": {"id": "ch_mock_000", "object": "charge", "status": "succeeded", "amount": 2000}}
    ],
    "api.sendgrid.com": [...],
    "api.twilio.com": [...],
}

class MockingEngine:
    
    async def enable(self, session_id: str):
        """Inject /etc/hosts entries and start mock server in container."""
        hosts_entries = "\n".join([f"127.0.0.1 {domain}" for domain in MOCK_DOMAINS.keys()])
        
        # Append to /etc/hosts inside container
        await sandbox_manager.execute_sync(
            session_id,
            f"echo '{hosts_entries}' >> /etc/hosts"
        )
        # Start internal mock server on port 443 (with self-signed cert)
        await sandbox_manager.execute_sync(
            session_id,
            "node /usr/local/lib/agentdesk-mock/server.js &"
        )
    
    async def disable(self, session_id: str):
        # Remove injected hosts entries
        await sandbox_manager.execute_sync(
            session_id,
            "grep -v 'agentdesk-mock' /etc/hosts > /tmp/hosts.clean && mv /tmp/hosts.clean /etc/hosts"
        )
```

### 5.7 Context Compression Pipeline (`packages/backend/app/features/compression.py`)

```python
import re

class ContextCompressor:
    
    def compress_terminal_output(self, raw_output: str, max_tokens: int = 2000) -> str:
        """Multi-stage compression of sandbox command output."""
        
        # Stage 1: Strip noise
        output = self._strip_ansi(raw_output)
        output = self._strip_progress_bars(output)  # npm/pip install progress
        output = self._strip_blank_lines(output)
        
        # Stage 2: If still too long, extract errors and summary
        if self._estimate_tokens(output) > max_tokens:
            output = self._extract_signal(output)
        
        # Stage 3: LLMLingua (cloud only, requires GPU)
        if self._estimate_tokens(output) > max_tokens and self.llmlingua_available:
            output = self.llmlingua.compress_prompt(output, rate=0.5, force_tokens=['\n', '!', '?', '.'])
        
        return output
    
    def generate_repo_map(self, session_id: str) -> str:
        """Generate compact structural summary of /workspace using tree-sitter."""
        # Use tree-sitter to parse all .js, .ts, .py, .go files
        # Extract: file path, exported functions/classes, key variables
        # Return compact summary:
        # src/server.js: [express app] routes: GET /, POST /api/users
        # src/models/User.js: [class User] methods: save(), find(), delete()
        # tests/server.test.js: [jest suite] 4 tests
        pass
    
    def _strip_progress_bars(self, text: str) -> str:
        # Match npm/pip progress indicators: [=====>    ] 45%
        return re.sub(r'\[=*>?\s*\]\s*\d+%.*', '', text)
    
    def _strip_ansi(self, text: str) -> str:
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        return ansi_escape.sub('', text)
    
    def _extract_signal(self, text: str) -> str:
        """Keep only error lines, warnings, and final summary lines."""
        lines = text.split('\n')
        signal_lines = [l for l in lines if any(k in l.lower() for k in 
                        ['error', 'warn', 'fail', 'exception', 'traceback', 'passed', 'failed', '✓', '✗'])]
        return '\n'.join(signal_lines)
```

### 5.8 Guardrails Engine (`packages/backend/app/features/guardrails.py`)

```python
import tomli, re
from dataclasses import dataclass

@dataclass
class GuardrailResult:
    blocked: bool
    reason: str = ""
    policy_source: str = ""  # "builtin" | "project"

DEFAULT_BLOCKED = [
    "rm -rf /", "rm -rf /*", ":(){ :|:& };:",  # fork bomb
    "mkfs", "dd if=", "wipefs",
    "> /dev/sda", "chmod -R 777 /",
    "shutdown", "reboot", "init 0",
    "curl.*|.*sh", "wget.*|.*sh",  # pipe to shell
]

DEFAULT_PROTECTED_PATHS = [".env", ".env.*", "*.pem", "*.key", ".ssh/*"]

class GuardrailsEngine:
    
    def __init__(self, project_dir: str):
        self.builtin_blocked = DEFAULT_BLOCKED
        self.project_policy = self._load_project_policy(project_dir)
    
    def _load_project_policy(self, project_dir: str) -> dict:
        policy_path = Path(project_dir) / "agentdesk.toml"
        if policy_path.exists():
            with open(policy_path, "rb") as f:
                return tomli.load(f)
        return {}
    
    async def check(self, command: str) -> GuardrailResult:
        # Check builtin blacklist
        for pattern in self.builtin_blocked:
            if re.search(pattern, command, re.IGNORECASE):
                return GuardrailResult(blocked=True, reason=f"Matches built-in blocked pattern: {pattern}", policy_source="builtin")
        
        # Check project policy
        project_blocked = self.project_policy.get("security", {}).get("blocked_commands", [])
        for pattern in project_blocked:
            if pattern in command:
                return GuardrailResult(blocked=True, reason=f"Blocked by project policy: {pattern}", policy_source="project")
        
        # Check protected file access
        protected = self.project_policy.get("security", {}).get("protected_files", DEFAULT_PROTECTED_PATHS)
        for pattern in protected:
            if re.search(pattern.replace("*", ".*"), command):
                return GuardrailResult(blocked=True, reason=f"Attempted access to protected file: {pattern}", policy_source="project")
        
        return GuardrailResult(blocked=False)
```

---

## 6. Frontend Specification

### 6.1 Component Tree

```
App.tsx
├── TopBar.tsx
│   ├── SessionBadge.tsx        # session name + status dot
│   ├── MockingToggle.tsx       # enable/disable safe mocking
│   ├── ShareButton.tsx         # generate share link
│   └── CloudBanner.tsx         # upsell (local only)
├── MainLayout.tsx              # react-resizable-panels
│   ├── FileTree.tsx
│   │   └── TreeNode.tsx        # recursive file/folder item
│   ├── EditorArea.tsx
│   │   ├── TabBar.tsx
│   │   └── MonacoEditor.tsx    # @monaco-editor/react
│   └── RightPanel.tsx
│       ├── PanelTabs.tsx
│       ├── BrowserPreview.tsx  # <img> refreshed on SCREENSHOT event
│       ├── Terminal.tsx        # xterm.js + WebSocket attach
│       └── Timeline.tsx        # snapshot dots + rollback
├── GuardrailModal.tsx          # blocks UI on GUARDRAIL_BLOCKED
├── StatusBar.tsx               # CPU%, RAM, MCP status, credits
└── Modals/
    ├── ShareModal.tsx
    └── UpgradeModal.tsx        # cloud upsell
```

### 6.2 State Management (Zustand)

```typescript
// store/sandbox.ts
import { create } from 'zustand'

interface SandboxState {
  sessionId: string | null
  status: 'idle' | 'running' | 'waiting_approval' | 'error'
  files: FileNode[]
  openFiles: OpenFile[]
  activeFile: string | null
  snapshots: Snapshot[]
  mockingEnabled: boolean
  guardrailPending: GuardrailEvent | null
  resources: { cpu: number; ram_mb: number; credits?: number }
  
  // Actions
  setStatus: (s: SandboxState['status']) => void
  setFiles: (files: FileNode[]) => void
  openFile: (path: string, content: string) => void
  addSnapshot: (snap: Snapshot) => void
  setGuardrailPending: (event: GuardrailEvent | null) => void
  setMocking: (enabled: boolean) => void
  updateResources: (r: SandboxState['resources']) => void
}

export const useSandboxStore = create<SandboxState>((set) => ({
  // ...initial state and actions
}))
```

### 6.3 Monaco Editor Configuration

```typescript
// components/MonacoEditor.tsx
import Editor, { useMonaco } from '@monaco-editor/react'
import { useSandboxStore } from '../store/sandbox'

export function MonacoEditor() {
  const monaco = useMonaco()
  const { activeFile, openFiles, setFileContent } = useSandboxStore()
  
  // Apply agent edits in real-time (from FILE_CHANGED WS event)
  useEffect(() => {
    if (!monaco || !activeFile) return
    const model = monaco.editor.getModels().find(m => m.uri.path === activeFile)
    if (model && model.getValue() !== currentContent) {
      // Use applyEdits for smooth, non-jarring updates
      model.applyEdits([{
        range: model.getFullModelRange(),
        text: currentContent
      }])
    }
  }, [currentContent])
  
  return (
    <Editor
      theme="agentdesk-light"        // custom white theme
      path={activeFile}
      defaultLanguage="javascript"
      options={{
        fontSize: 13,
        lineHeight: 20,
        fontFamily: "'SF Mono', 'Fira Code', monospace",
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
        renderLineHighlight: 'line',
        padding: { top: 14, bottom: 14 },
        glyphMargin: false,
        folding: false,
      }}
      beforeMount={(monaco) => {
        monaco.editor.defineTheme('agentdesk-light', {
          base: 'vs',
          inherit: true,
          rules: [],
          colors: {
            'editor.background': '#ffffff',
            'editor.lineHighlightBackground': '#f8f8f7',
            'editorLineNumber.foreground': '#c4c2bc',
            'editorCursor.foreground': '#7c3aed',
          }
        })
      }}
    />
  )
}
```

### 6.4 Terminal Configuration

```typescript
// components/Terminal.tsx
import { Terminal as XTerm } from '@xterm/xterm'
import { AttachAddon } from '@xterm/addon-attach'
import { FitAddon } from '@xterm/addon-fit'
import { WebLinksAddon } from '@xterm/addon-web-links'

export function Terminal() {
  const containerRef = useRef<HTMLDivElement>(null)
  const termRef = useRef<XTerm>()
  
  useEffect(() => {
    const term = new XTerm({
      theme: {
        background: '#ffffff',
        foreground: '#1a1a18',
        cursor: '#7c3aed',
        selectionBackground: '#ede9fe',
        black: '#1a1a18', brightBlack: '#6b6b68',
        green: '#15803d', brightGreen: '#16a34a',
        red: '#dc2626', brightRed: '#ef4444',
        yellow: '#d97706', blue: '#0369a1',
        cyan: '#0891b2', magenta: '#7c3aed',
        white: '#f5f4f0', brightWhite: '#ffffff',
      },
      fontFamily: "'SF Mono', 'Fira Code', monospace",
      fontSize: 12,
      lineHeight: 1.5,
      cursorBlink: true,
      cursorStyle: 'block',
    })
    
    const fitAddon = new FitAddon()
    term.loadAddon(fitAddon)
    term.loadAddon(new WebLinksAddon())
    
    // Attach to WebSocket stream from backend
    const ws = new WebSocket(`ws://localhost:8080/ws/terminal/${sessionId}`)
    term.loadAddon(new AttachAddon(ws))
    
    term.open(containerRef.current!)
    fitAddon.fit()
    termRef.current = term
    
    return () => { term.dispose(); ws.close() }
  }, [])
}
```

---

## 7. Cloud Infrastructure

### 7.1 Control Plane API Routes

```
POST   /v1/auth/token              # Exchange Clerk JWT for AgentDesk token
GET    /v1/auth/me                 # Current user + plan info

POST   /v1/sandboxes               # Provision new MicroVM
GET    /v1/sandboxes/:id           # Sandbox status
DELETE /v1/sandboxes/:id           # Tear down sandbox
GET    /v1/sandboxes/:id/logs      # Audit log for session

POST   /v1/relay/rooms             # Create share room
GET    /v1/relay/rooms/:id         # Room metadata
WS     /v1/relay/rooms/:id/host    # Host WebSocket
WS     /v1/relay/rooms/:id/client  # Client WebSocket

POST   /v1/billing/checkout        # Create Stripe Checkout session
POST   /v1/billing/portal          # Create Stripe Customer Portal link
POST   /v1/webhooks/stripe         # Stripe event handler

GET    /v1/usage/current           # Current month compute usage
GET    /health                     # Health check
```

### 7.2 Supabase Database Schema (SQL)

```sql
-- Users
CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  clerk_user_id TEXT UNIQUE NOT NULL,
  email TEXT NOT NULL,
  plan TEXT NOT NULL DEFAULT 'free',   -- 'free' | 'pro' | 'team' | 'enterprise'
  stripe_customer_id TEXT,
  credits_remaining_minutes INT DEFAULT 300,  -- 5 free hours
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Sandbox sessions
CREATE TABLE sandbox_sessions (
  id TEXT PRIMARY KEY,               -- e.g. sb_4f2a
  user_id UUID REFERENCES users(id),
  status TEXT DEFAULT 'running',     -- 'running' | 'suspended' | 'destroyed'
  mode TEXT NOT NULL,                -- 'local' | 'cloud'
  microvm_id TEXT,                   -- cloud only
  project_dir TEXT,
  started_at TIMESTAMPTZ DEFAULT NOW(),
  ended_at TIMESTAMPTZ,
  total_minutes INT DEFAULT 0
);

-- Snapshots (Time Travel)
CREATE TABLE snapshots (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id TEXT REFERENCES sandbox_sessions(id),
  git_hash TEXT NOT NULL,
  label TEXT NOT NULL,
  command TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Audit log (cloud + enterprise)
CREATE TABLE audit_log (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id TEXT REFERENCES sandbox_sessions(id),
  user_id UUID REFERENCES users(id),
  event_type TEXT NOT NULL,          -- 'command_executed' | 'file_written' | 'guardrail_blocked' | ...
  payload JSONB,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- API keys (for CLI auth)
CREATE TABLE api_keys (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES users(id),
  key_hash TEXT UNIQUE NOT NULL,     -- SHA-256 of the actual key
  label TEXT,
  last_used_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes
CREATE INDEX ON sandbox_sessions(user_id, status);
CREATE INDEX ON audit_log(session_id, created_at DESC);
CREATE INDEX ON snapshots(session_id, created_at DESC);
```

### 7.3 Redis Key Patterns

```
# Session state (TTL = 900s, reset on every activity)
session:{id}:state          → JSON: {status, microvm_ip, mcp_endpoint}
session:{id}:last_active    → UNIX timestamp (TTL = 900)
session:{id}:resources      → JSON: {cpu_pct, ram_mb, updated_at}

# Relay rooms
relay:room:{room_id}        → JSON: {session_id, write_access, created_at} (TTL = 86400)

# Credit cache (avoid DB hit on every MCP call)
user:{id}:credits           → integer minutes remaining (TTL = 300)

# Rate limiting
ratelimit:{user_id}:mcp     → request count (TTL = 60)

# Pub/Sub channels
sandbox:{id}:events         → sandbox event stream (WebSocket fan-out)
relay:{room_id}:stream      → relay event stream
```

---

## 8. Database Schema

See Section 7.2 above for Supabase SQL.

**SQLite (local mode)** — same schema, single file at `~/.agentdesk/local.db`.

---

## 9. API Reference

### MCP Tool Response Formats

```typescript
// execute_command response
{
  stdout: string,
  stderr: string,
  exit_code: number,
  duration_ms: number,
  compressed: boolean,         // true if LLMLingua was applied
  repo_map: string,            // tree-sitter structural summary
  snapshot_created: boolean,
  snapshot_hash?: string
}

// read_write_file response
{
  success: boolean,
  content?: string,            // for "read" action
  tree?: FileNode[],           // for "list" action
  path: string,
  bytes?: number
}

// view_browser_state response
{
  screenshot_b64: string,      // base64 PNG (multimodal)
  url: string,
  title: string,
  dom_summary: string,         // simplified DOM for text-only models
  console_errors: string[],    // JS console errors detected
  network_blocked: string[]    // domains blocked by mocking engine
}
```

---

## 10. Docker & Deployment

### 10.1 Sandbox Image (`sandbox-image/Dockerfile`)

```dockerfile
FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV NODE_VERSION=20
ENV PYTHON_VERSION=3.11

# System deps
RUN apt-get update && apt-get install -y \
    curl wget git build-essential \
    ca-certificates gnupg lsb-release \
    jq vim nano tree htop \
    --no-install-recommends && rm -rf /var/lib/apt/lists/*

# Node.js 20 LTS
RUN curl -fsSL https://deb.nodesource.com/setup_${NODE_VERSION}.x | bash - \
    && apt-get install -y nodejs

# Python 3.11
RUN add-apt-repository ppa:deadsnakes/ppa -y \
    && apt-get install -y python${PYTHON_VERSION} python${PYTHON_VERSION}-pip python3-venv

# Playwright + Chromium (headless)
RUN npx playwright install --with-deps chromium

# AgentDesk mock server
COPY mock-server/ /usr/local/lib/agentdesk-mock/
RUN cd /usr/local/lib/agentdesk-mock && npm install --production

WORKDIR /workspace
```

### 10.2 Docker Compose (Enterprise)

```yaml
version: '3.9'

services:
  frontend:
    image: agentdesk/frontend:latest
    restart: always
    ports: ["80:80", "443:443"]
    environment:
      - BACKEND_URL=http://backend:8080
      - AUTH_MODE=${AUTH_MODE:-none}  # 'none' | 'clerk' | 'sso'
    depends_on: [backend]
    networks: [agentdesk]

  backend:
    image: agentdesk/backend:latest
    restart: always
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock  # Docker-in-Docker
      - agentdesk-data:/data
      - ${PROJECT_DIR:-.}:/workspace:ro
    environment:
      - DATABASE_URL=sqlite:////data/agentdesk.db
      - REDIS_URL=redis://redis:6379
      - OLLAMA_HOST=http://ollama:11434
      - LICENSE_KEY=${AGENTDESK_LICENSE_KEY}
      - AUDIT_LOG_PATH=/data/audit.log
    depends_on: [redis]
    networks: [agentdesk]

  redis:
    image: redis:7-alpine
    restart: always
    command: redis-server --appendonly yes
    volumes: [redis-data:/data]
    networks: [agentdesk]

  ollama:                         # optional — enable for air-gapped AI
    image: ollama/ollama:latest
    restart: always
    profiles: [ai]
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
    volumes: [ollama-models:/root/.ollama]
    networks: [agentdesk]

  tailscale:                      # optional — secure network tunnel
    image: tailscale/tailscale:latest
    restart: always
    profiles: [secure-network]
    environment:
      - TS_AUTHKEY=${TAILSCALE_AUTH_KEY}
      - TS_STATE_DIR=/var/lib/tailscale
    volumes:
      - tailscale-data:/var/lib/tailscale
      - /dev/net/tun:/dev/net/tun
    cap_add: [NET_ADMIN, NET_RAW]
    networks: [agentdesk]

volumes:
  agentdesk-data:
  redis-data:
  ollama-models:
  tailscale-data:

networks:
  agentdesk:
    driver: bridge
    internal: false
```

### 10.3 Development docker-compose

```yaml
# docker-compose.dev.yml
version: '3.9'
services:
  backend:
    build: ./packages/backend
    volumes:
      - ./packages/backend:/app   # hot reload
      - /var/run/docker.sock:/var/run/docker.sock
    command: uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
    ports: ["8080:8080"]

  frontend:
    build: ./packages/frontend
    volumes:
      - ./packages/frontend/src:/app/src  # hot reload
    command: npm run dev -- --host 0.0.0.0 --port 3000
    ports: ["3000:3000"]
```

---

## 11. Cursor Rules (`.cursorrules`)

Save this file at the root of the `agentdesk/` repository. Cursor will apply these rules as system context for all AI-assisted edits in this project.

```
# AgentDesk — Cursor Rules
# These rules apply to all AI-assisted code generation in this project.

## Project identity
You are building AgentDesk: a local-first sandbox infrastructure for AI coding agents.
The product has two tiers: a free local tier (Docker on user's machine) and a paid cloud tier (MicroVMs).
Never conflate the two — local mode never requires auth or network; cloud mode always requires both.

## Architecture rules
- Backend: Python 3.11+, FastAPI, async-first. All I/O must be async (asyncio, aiofiles, httpx).
- MCP: always use the official `mcp` Python SDK. Never hand-roll JSON-RPC.
- Frontend: React 18, TypeScript strict mode, Tailwind CSS only (no CSS modules, no styled-components).
- State: Zustand only. No Redux, no Context for shared state.
- Docker: use `docker-py` for container management, never shell out to `docker` CLI.

## Code style
- Python: black formatter, ruff linter. Type hints required on all function signatures.
- TypeScript: strict mode, no `any`. Use discriminated unions for all event types.
- Imports: absolute imports in Python (from app.sandbox.manager import ...). No relative imports beyond one level.
- No print() in Python backend — use Python `logging` module with structured JSON output.
- No console.log() in frontend — use the debug utility from `src/utils/debug.ts`.

## Security rules (NEVER violate)
- NEVER execute commands in the host OS. ALL command execution goes through SandboxManager.execute().
- NEVER expose the Docker socket URL to the frontend or to any user-facing API.
- NEVER store API keys or secrets in code. All secrets come from environment variables via pydantic-settings.
- ALWAYS validate Guardrails before executing any MCP execute_command tool call.
- ALWAYS create a git snapshot before any file write or command that modifies /workspace.
- ALWAYS sanitize file paths (prevent path traversal: ../../etc/passwd).

## Feature flags (do not implement cloud features in local mode)
Local-only: SandboxManager, MCP server, FileSystem, Playwright, GuardrailsEngine, SnapshotManager
Cloud-only: AuthMiddleware, BillingMiddleware, MicroVMProvisioner, AuditLogger, RelayServer (full)
Shared: ContextCompressor, MockingEngine, EventBus, WebSocketHandler

## Naming conventions
- Sandbox sessions: always prefixed `sb_` + 8 hex chars (e.g. sb_4f2a19e3)
- WS events: SCREAMING_SNAKE_CASE (e.g. FILE_CHANGED, GUARDRAIL_BLOCKED)
- API routes: lowercase, hyphenated, versioned (e.g. /v1/sandbox-sessions)
- Python classes: PascalCase. Functions: snake_case. Constants: SCREAMING_SNAKE.
- React components: PascalCase files and exports. Hooks: useCamelCase.

## When generating new code
1. Read the existing module structure in packages/ before adding new files.
2. Reuse existing utilities (event_bus, sandbox_manager, db) — do not duplicate.
3. Add TypeScript types to src/types/events.ts for all new WS event shapes.
4. Add the new feature to FEATURES dict in app/config.py with a feature flag.
5. Write at least one pytest test (backend) or vitest test (frontend) per new function.

## Prompt patterns for this project
When asked to "add a feature":
1. Identify which module it belongs to (sandbox, features, cloud, frontend).
2. Design the WS event shape first (if it has UI).
3. Implement backend (Python), then MCP tool update (if needed), then frontend component.

## Do not
- Do NOT install new npm packages without checking packages/frontend/package.json first.
- Do NOT add new Python dependencies without checking packages/backend/requirements.txt first.
- Do NOT create API endpoints outside of packages/backend/app/main.py router registration.
- Do NOT hardcode ports — always use settings.BACKEND_PORT, settings.FRONTEND_PORT.
- Do NOT use `any` in TypeScript.
- Do NOT write blocking synchronous code in the FastAPI backend.
```

---

## 12. Claude Code Configuration (`CLAUDE.md`)

Save this at the repository root. Claude Code reads this file as project context.

```markdown
# AgentDesk — Project Context for Claude Code

## What this project is
AgentDesk is a Python + React monorepo that provides an AI agent sandbox infrastructure.
It lets coding agents (Cursor, Claude Code) run code in an isolated Docker container
and gives developers a real-time web IDE to watch the agent work.

## Repository layout (read this before touching any file)
- packages/cli/         → Python CLI (typer). Entry point: agentdesk/main.py
- packages/backend/     → FastAPI server. Entry point: app/main.py
- packages/frontend/    → React + Vite app. Entry point: src/main.tsx
- sandbox-image/        → Custom Docker image built and pushed as agentdesk/sandbox:latest
- docker-compose.yml    → Enterprise bundle (not for development)
- docker-compose.dev.yml → Use this for local development

## How to run the project locally for development
```bash
# Terminal 1: backend
cd packages/backend && pip install -r requirements.txt && uvicorn app.main:app --reload

# Terminal 2: frontend
cd packages/frontend && npm install && npm run dev

# Terminal 3: test the CLI
cd packages/cli && pip install -e . && agentdesk start --no-open
```

## Key files to understand before editing
- app/mcp_server.py          → All MCP tool definitions. Never remove tools without updating tests.
- app/sandbox/manager.py     → All Docker operations. Only file that calls docker-py.
- app/features/guardrails.py → Security middleware. Runs before EVERY execute_command call.
- app/features/snapshots.py  → Git snapshot system. Runs before EVERY write operation.
- src/hooks/useSandboxWS.ts  → WebSocket connection + event dispatch. All frontend state flows through here.
- src/store/sandbox.ts       → Zustand store. Only place where global state is mutated.

## Non-obvious design decisions
1. The sandbox Docker container has /workspace mounted from the user's project directory.
   This means file edits in the container are immediately visible on the host. The file tree
   in the frontend refreshes via FILE_CHANGED WebSocket events, not polling.

2. The MCP server runs in two modes:
   - stdio: used when Cursor/Claude Code calls it as a subprocess (local mode)
   - SSE (HTTP): used when the frontend connects to the cloud API
   The same server.py handles both via the transport abstraction in the `mcp` SDK.

3. Time Travel snapshots use git inside the sandbox container (not the host repo).
   The git repo in /workspace is ephemeral and separate from the user's actual project git.
   This is by design — we never want to pollute the user's git history.

4. Safe Mocking modifies /etc/hosts inside the Docker container only.
   It does NOT affect the user's machine. The mock server runs on port 443 inside the container
   using a self-signed cert. The container's Node.js is configured to accept this cert.

5. Cloud mode uses the same frontend code as local mode.
   The only difference is that VITE_BACKEND_URL points to the cloud API instead of localhost.
   Feature flags in the Zustand store hide cloud-only UI elements in local mode.

## Environment variables
See .env.example for all required vars. Key ones:
- MODE=local|cloud
- DOCKER_SOCKET=/var/run/docker.sock
- SANDBOX_IMAGE=agentdesk/sandbox:latest
- SUPABASE_URL, SUPABASE_KEY (cloud only)
- STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET (cloud only)
- CLERK_SECRET_KEY (cloud only)

## Testing
Backend: pytest packages/backend/tests/
Frontend: cd packages/frontend && npm run test
```

---

## 13. Development Prompt Sequence

Use these prompts in exact order inside Cursor Composer or Claude Code. Each prompt builds on the previous one.

### Phase 1 — Local Core

**Prompt 1.1 — Project scaffold:**
```
Read the repository structure in CLAUDE.md and create the full monorepo scaffold for AgentDesk.
Create all empty directories and __init__.py files as described. Create packages/backend/requirements.txt
with all dependencies from Section 3.1 of the blueprint. Create packages/frontend/package.json
with all dependencies from Section 3.2. Create .env.example with all variables from Section 14.
Do not write any logic yet — only create the file structure.
```

**Prompt 1.2 — Sandbox Docker image:**
```
Create sandbox-image/Dockerfile based on the spec in Section 10.1. Then create
sandbox-image/install.sh that installs Node.js 20, Python 3.11, Git, Playwright with
Chromium dependencies, and verifies all installations. Create sandbox-image/mock-server/server.js
as an Express server that reads mock response definitions from sandbox-image/mock-server/responses/
and serves them on HTTPS port 443 with a self-signed cert. Add pre-canned responses for
OpenAI chat completions, Stripe charges, and Sendgrid email send endpoints.
```

**Prompt 1.3 — SandboxManager:**
```
Implement packages/backend/app/sandbox/manager.py exactly as specified in Section 5.3.
The class must: create Docker containers with the agentdesk/sandbox:latest image and correct
security options (cap_drop ALL, no-new-privileges), stream command output as an async generator,
initialize a git repo in /workspace on container creation, read CPU and RAM from Docker stats API.
Write pytest tests in packages/backend/tests/test_sandbox_manager.py that test: container creation,
command execution, file write/read, container cleanup.
```

**Prompt 1.4 — MCP Server:**
```
Implement packages/backend/app/mcp_server.py as specified in Section 5.2. Use the official
`mcp` Python SDK. Expose exactly three tools: execute_command, read_write_file, view_browser_state.
Before executing execute_command, always call guardrails.check() and snapshot_manager.create_snapshot().
Handle both stdio and SSE transports. After each tool call, emit the appropriate WebSocket event
to the event bus (TERMINAL_OUTPUT, FILE_CHANGED, SCREENSHOT). Return structured JSON results
in the format defined in Section 9.
```

**Prompt 1.5 — Guardrails + Snapshots:**
```
Implement packages/backend/app/features/guardrails.py as in Section 5.8, and
packages/backend/app/features/snapshots.py as in Section 5.4. The GuardrailsEngine must
read project policy from agentdesk.toml in the project directory if it exists, falling back
to DEFAULT_BLOCKED patterns. The SnapshotManager must run `git add -A && git commit` inside
the sandbox container via SandboxManager.execute_sync() and notify the frontend via event_bus.
Write tests for: blocked command detection, protected path detection, policy file loading,
snapshot creation, and rollback.
```

**Prompt 1.6 — CLI with auto-hook:**
```
Implement packages/cli/agentdesk/main.py as in Section 5.1. The `start` command must:
1. Check Docker is running (docker info) and show a friendly error if not.
2. Check if agentdesk/sandbox:latest exists locally, pull if missing, show Rich progress bar.
3. Start the FastAPI backend as a subprocess, wait for GET /health to return 200.
4. Auto-configure Cursor and Claude Code by writing to their MCP config files (detect OS path).
5. Back up original config to ~/.agentdesk/backups/.
6. Print a Rich-formatted startup message with the localhost:3000 URL.
7. Open http://localhost:3000 in the default browser.
8. Register SIGINT handler that: restores IDE configs, stops backend subprocess, removes container.
Use `rich` for all terminal output. No raw print() calls.
```

**Prompt 1.7 — Frontend scaffold:**
```
Create the React + Vite + TypeScript frontend in packages/frontend/ with the component tree
from Section 6.1. Implement the three-panel layout using react-resizable-panels (draggable dividers).
Use Tailwind CSS with a pure white, minimal design: white backgrounds, 0.5px #e2e0da borders,
#1a1a18 text, #7c3aed accent color for active states. Implement useSandboxWS hook that connects
to ws://localhost:8080/ws and dispatches all incoming events to the Zustand store as defined
in Section 6.2. All panels should be empty placeholders at this stage — just correct layout.
```

**Prompt 1.8 — Monaco + Terminal + Preview:**
```
Implement the three right-panel components:
1. MonacoEditor.tsx — use @monaco-editor/react with the custom white theme from Section 6.3.
   The editor should update non-destructively when FILE_CHANGED events arrive (use applyEdits).
2. Terminal.tsx — use xterm.js with the white theme from Section 6.4. Attach to
   ws://localhost:8080/ws/terminal/{sessionId}. Resize automatically when panel is resized.
3. BrowserPreview.tsx — render an <img> tag updated by SCREENSHOT events (base64 PNG).
   Show a "Playwright · Ns ago" footer and a pulsing green "live" indicator.
```

**Prompt 1.9 — Timeline + GuardrailModal:**
```
Implement Timeline.tsx: a horizontal row of dots (one per snapshot from the Zustand store).
Completed snapshots are purple filled, current is black filled, future are transparent.
Clicking a dot sends a ROLLBACK_REQUEST to the backend via the WS event bus.
Use framer-motion for the dot-appearing animation when a new SNAPSHOT_CREATED event arrives.

Implement GuardrailModal.tsx: a centered overlay (not position:fixed — use a full-height flex
container) that appears when GUARDRAIL_BLOCKED is in the store. Show the blocked command in a
red monospace box. Deny button sends {type: 'GUARDRAIL_RESPONSE', allow: false}. Allow sends
{allow: true}. Blur the background behind the modal.
```

### Phase 2 — Cloud

**Prompt 2.1 — Auth middleware:**
```
Implement packages/backend/app/cloud/auth.py. It should validate Clerk JWT tokens from the
Authorization: Bearer header. Use python-jose to decode the JWT, verifying the signature
against Clerk's JWKS endpoint (cache the JWKS response for 1 hour using Redis). Create a
FastAPI dependency inject_user that returns the current user from Supabase (or raises 401).
Write the cloud-only middleware that skips auth entirely in local MODE.
```

**Prompt 2.2 — Billing middleware + Stripe webhooks:**
```
Implement packages/backend/app/cloud/billing.py. Create: (1) a FastAPI dependency
check_credits that reads user credits from Redis cache (fallback to Supabase), and returns
402 with {error: "credits_exhausted", upgrade_url: "..."} if <= 0; (2) a background task
that decrements credits by 1 minute every 60 seconds while a sandbox session is active;
(3) a Stripe webhook handler at POST /v1/webhooks/stripe that handles checkout.session.completed
(add credits to user) and customer.subscription.deleted (reset to free tier). Use stripe-python
and verify webhook signatures.
```

---

## 14. Environment Variables Reference

```bash
# .env.example

# Core
MODE=local                          # 'local' | 'cloud'
BACKEND_PORT=8080
FRONTEND_PORT=3000

# Docker
DOCKER_SOCKET=/var/run/docker.sock
SANDBOX_IMAGE=agentdesk/sandbox:latest
SANDBOX_MEM_LIMIT=4g
SANDBOX_CPU_LIMIT=2
SANDBOX_IDLE_TIMEOUT_SECONDS=900

# Paths
DATA_DIR=~/.agentdesk
BACKUP_DIR=~/.agentdesk/backups
AUDIT_LOG_PATH=~/.agentdesk/audit.log

# Cloud only (leave empty for local mode)
SUPABASE_URL=
SUPABASE_KEY=
REDIS_URL=redis://localhost:6379
CLERK_SECRET_KEY=
CLERK_JWKS_URL=https://YOUR_INSTANCE.clerk.accounts.dev/.well-known/jwks.json

# Stripe (cloud only)
STRIPE_SECRET_KEY=
STRIPE_WEBHOOK_SECRET=
STRIPE_PRICE_PRO=price_xxx
STRIPE_PRICE_TEAM=price_yyy

# Relay
RELAY_URL=wss://relay.agentdesk.dev
RELAY_SECRET=

# AI (optional)
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=llama3

# Feature flags
ENABLE_LLMLINGUA=false             # requires GPU, cloud only
ENABLE_TREESITTER_REPOMAP=true
ENABLE_MOCKING=true
ENABLE_SNAPSHOTS=true
ENABLE_GUARDRAILS=true
```

---

## 15. Testing Strategy

### Backend (pytest)

```
packages/backend/tests/
├── unit/
│   ├── test_sandbox_manager.py    # container lifecycle
│   ├── test_guardrails.py         # blocked patterns, policy file
│   ├── test_snapshots.py          # git operations
│   ├── test_compression.py        # log filtering, token counting
│   └── test_mocking.py            # /etc/hosts injection
├── integration/
│   ├── test_mcp_server.py         # full MCP round-trip
│   ├── test_ws_events.py          # WebSocket event emission
│   └── test_billing.py            # Stripe webhook handling
└── conftest.py                    # pytest fixtures (mock Docker, mock Redis)
```

Key fixtures:
```python
@pytest.fixture
def mock_docker(mocker):
    """Replace docker.from_env() with a mock that returns fake containers."""

@pytest.fixture
def test_sandbox(mock_docker):
    """Pre-created SandboxManager with a mock container."""

@pytest.fixture
async def mcp_client(test_sandbox):
    """Connected MCP client for integration tests."""
```

### Frontend (vitest + React Testing Library)

```
packages/frontend/src/__tests__/
├── components/
│   ├── FileTree.test.tsx
│   ├── Terminal.test.tsx
│   ├── Timeline.test.tsx
│   └── GuardrailModal.test.tsx
└── hooks/
    └── useSandboxWS.test.ts
```

---

## 16. Security Model

### Threat Model

| Threat | Mitigation |
|---|---|
| Agent runs `rm -rf /` | GuardrailsEngine blacklist; blocks before execution |
| Agent exfiltrates `.env` | Protected paths list; blocks file read |
| Agent runs infinite loop | CPU cap (2 cores) + Idle timeout (15 min) |
| Malicious Docker escape | `cap_drop ALL`, `no-new-privileges`, gVisor (cloud) |
| Path traversal (`../../etc/passwd`) | `Path.resolve()` + check starts with `/workspace` |
| Session hijacking (cloud) | JWT validation + per-session ephemeral tokens |
| Share link abuse | TTL 24h, read-only by default, revocable via SIGINT |
| API key leakage | Keys stored as SHA-256 hash in DB; never returned after creation |

### Policy File (`agentdesk.toml`)

Users place this in their project root:

```toml
[security]
# Commands that require human approval before execution
blocked_commands = ["rm -rf", "DROP TABLE", "curl | sh"]

# Files the agent cannot read or modify
protected_files = [".env", ".env.*", "*.pem", "*.key", "secrets/*"]

# Disable outbound network (agent can only talk to localhost)
allow_network = false

# Maximum sandbox runtime before forced shutdown
max_session_minutes = 120

[mocking]
# Enable safe mocking by default for this project
enabled = true
additional_domains = ["api.mycompany.com", "internal.service"]
```

---

## 17. Monetization Hooks

### Upsell Trigger Points (Local → Cloud)

| Trigger | Location | Message |
|---|---|---|
| Session > 4 hours active | StatusBar | "Running locally for 4h. Switch to cloud to free up your CPU →" |
| Share link requested | ShareButton | "Share links require a cloud session. Upgrade to share →" |
| Credits = 0 (cloud) | TopBar | "Cloud credits exhausted. Upgrade to Pro for unlimited hours →" |
| Team feature accessed | Any team UI | "Team workspaces are Pro+. Start your trial →" |
| Audit log accessed | Sidebar | "Full audit logs are a Cloud feature →" |

### Credit Consumption Logic

```python
# Cloud billing: 1 credit = 1 minute of active sandbox compute
# Active = any MCP call received OR WebSocket client connected in last 60s
# Idle = no activity for 60s → sandbox suspended, billing paused

CREDIT_DEDUCTION_INTERVAL = 60  # seconds
CREDITS_PER_MINUTE = 1

async def billing_loop(session_id: str, user_id: str):
    while session := db.sessions.get(session_id):
        if session.status == "running":
            remaining = await redis.decrby(f"user:{user_id}:credits", CREDITS_PER_MINUTE)
            if remaining <= 0:
                await event_bus.emit(session_id, "SESSION_EXPIRED", {})
                await sandbox_manager.suspend(session_id)
                break
        await asyncio.sleep(CREDIT_DEDUCTION_INTERVAL)
```

---

## 18. Launch Checklist

### Phase 1 — Open Source Launch (Month 1)

- [ ] Sandbox image published to Docker Hub (`agentdesk/sandbox:latest`)
- [ ] CLI installable via `pip install agentdesk`
- [ ] MCP auto-hook working for Cursor on macOS, Linux, Windows
- [ ] MCP auto-hook working for Claude Code
- [ ] Web IDE opens automatically on `agentdesk start`
- [ ] Time Travel (snapshot + rollback) functional
- [ ] Safe Mocking functional (OpenAI + Stripe + Sendgrid)
- [ ] Guardrails functional (builtin + agentdesk.toml)
- [ ] README with 30-second GIF demo
- [ ] GitHub repo public with MIT license
- [ ] Post on Hacker News (Show HN), /r/LocalLLaMA, /r/cursor, /r/ClaudeAI

### Phase 2 — Cloud Launch (Month 2–3)

- [ ] Supabase project set up with schema from Section 8
- [ ] Clerk authentication configured
- [ ] gVisor containers running on Hetzner
- [ ] `agentdesk start --cloud` working end-to-end
- [ ] Stripe products + pricing configured
- [ ] Billing webhooks deployed and tested
- [ ] CloudBanner upsell visible in local mode
- [ ] `agentdesk.dev` domain + Caddy TLS configured
- [ ] 5 beta users testing cloud mode

### Phase 3 — Enterprise (Month 4+)

- [ ] Docker Compose bundle with license key validation
- [ ] Audit log export (CSV + JSON)
- [ ] Clerk SSO / SAML integration tested
- [ ] Ollama air-gapped mode documented
- [ ] First paying enterprise customer
