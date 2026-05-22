# AgentDesk

**The complete sandbox for AI coding agents.** Give your agent a browser, a workspace, mock APIs, and persistent project context — all local, all free, MCP-native.

```
start coding → execute_command → view_browser_state → manage_snapshots
                  (build/test)      (screenshot/click)    (rollback if broken)
```

AgentDesk runs on your machine as an MCP server. Cursor, Claude Code, and any MCP-compatible IDE connect to it automatically.

---

## Quick start

```bash
npx agentdesk install     # install Python deps + Playwright (once)
npx agentdesk init        # interactive wizard: IDE, target URL, FREE_MODE
npx agentdesk             # start — auto-detects your running app
```

Need help at any point:

```bash
agentdesk --help
```

---

## What it does

| Problem | AgentDesk solution |
|---|---|
| Agent can't see the UI | `view_browser_state` → live Playwright screenshot |
| Agent breaks the codebase | `manage_snapshots` → rollback to any previous state |
| OpenAI/Anthropic API bills during dev | `--free-mode` → mock APIs, zero cost |
| Agent forgets context between sessions | `get_project_context` → persistent codebase index + goal + notes |
| Don't know what port your app is on | Port scanner detects it automatically |
| Need to replay API calls without paying again | Cassette system records once, replays forever |
| Can't test error states without breaking prod | `configure_network_mock` → inject custom responses |

---

## Installation

**Requirements:** Node.js 20+, Python 3.11+

```bash
# Option A — npx (no global install)
npx agentdesk --help

# Option B — global install
npm install -g agentdesk
agentdesk --help
```

`agentdesk install` handles the rest: Python dependencies, frontend build, Playwright Chromium.

---

## Commands

Run `agentdesk --help` for the full reference. Common commands:

```bash
agentdesk                              # start sandbox (auto-detects app URL)
agentdesk --target-url=URL             # start with explicit app URL
agentdesk --free-mode                  # start with mocking + cassette replay (zero API cost)
agentdesk --record-mode                # record real API calls as cassettes
agentdesk --cassette-mode              # replay recorded cassettes

agentdesk init                         # configure IDE MCP settings (interactive wizard)
agentdesk init --target-url=URL --ide=cursor
agentdesk status                       # is the server running? what URLs? which PIDs?
agentdesk doctor                       # check Python, Playwright, disk, API key, target URL
agentdesk demo                         # self-running 12-scenario demo (no API cost)
agentdesk reset                        # clear cassettes, memory, screenshots
agentdesk reset --all                  # also clear baselines and flows
agentdesk stop                         # stop the running sandbox
agentdesk watch                        # live TUI dashboard of agent activity
agentdesk mcp                          # MCP stdio server only (for Cursor/Claude Code)
agentdesk agent --browser-profile=web  # isolated agent-sandbox mode
```

---

## IDE setup

### Cursor

```bash
agentdesk init --target-url=http://localhost:5173 --ide=cursor
```

Writes `.cursor/mcp.json` and `.cursor/rules/agentdesk.md`. Restart Cursor — AgentDesk appears in the MCP panel.

### Claude Code

```bash
agentdesk init --target-url=http://localhost:5173 --ide=claudecode
```

Prints the `claude mcp add` command to run. Or use the interactive wizard without flags:

```bash
agentdesk init
```

### VS Code (Cline / Roo Cline)

```bash
agentdesk init --target-url=http://localhost:5173 --ide=vscode
```

Writes `.vscode/cline_mcp_settings.json`.

---

## Zero-cost local development

AgentDesk can eliminate API costs during development entirely.

### FREE_MODE — static mock responses

```bash
agentdesk --free-mode --target-url=http://localhost:5173
```

Intercepts all OpenAI, Anthropic, Stripe, GitHub, Slack, SendGrid, and Twilio calls at the browser and proxy level. Returns realistic static fixtures. Cost: **$0**.

Switch scenario from the **Settings** panel in the dashboard, or via MCP:

```
configure_mock_scenario { scenario: "error" }    # test error handling
configure_mock_scenario { scenario: "empty" }    # test empty states
configure_mock_scenario { scenario: "timeout" }  # test loading states
```

### RECORD_MODE + CASSETTE_MODE — real calls, replayed forever

```bash
# Record once (calls real APIs, saves cassettes in .agentdesk/cassettes/)
agentdesk --record-mode --target-url=http://localhost:5173

# Replay forever (no network, no cost)
agentdesk --cassette-mode --target-url=http://localhost:5173
```

Cassettes are keyed by `(method, URL, body hash)`. Manage them from the **Settings** panel or via `GET /v1/cassettes`.

---

## Auto-preview — no coordinates needed

When no `--target-url` is configured, AgentDesk scans 20 common dev ports (3000, 3001, 4173, 5173, 8080…) 2 seconds after startup. The first server that responds is set as the target automatically.

The browser preview fills in by itself. The agent can call `view_browser_state` without a URL:

```
view_browser_state { action: "screenshot" }
→ navigates to http://localhost:5173 automatically
```

To trigger a manual scan:

```
scan_dev_servers {}
→ { servers: [{ port: 5173, url: "...", framework: "Vite", title: "My App" }] }
```

---

## Persistent agent context

Context survives restarts. Stored in `.agentdesk/context.json`.

**At the start of a task:**
```
set_agent_goal { goal: "Add Google OAuth login", context: "Using Clerk, don't touch /api/auth/*" }
```

**When discovering something important:**
```
add_project_note { note: "Prisma migrations need to run after schema changes", category: "database" }
add_project_note { note: "Never edit .env.local directly — use .env.example as template", category: "gotcha" }
```

**At the start of any session:**
```
get_project_context {}
→ {
    codebase: { framework: "Next.js", stack: ["TypeScript", "Tailwind", "Prisma"], entry_points: [...] },
    goal: { text: "Add Google OAuth login", ... },
    notes: [{ text: "Prisma migrations...", category: "database" }],
    changelog: [{ file: "src/app/login/page.tsx", action: "written", at: "..." }]
  }
```

Every file write is logged automatically to the changelog. No manual tracking needed.

---

## MCP tools

| Tool | What it does |
|---|---|
| `execute_command` | Run shell commands. Auto-screenshot on success. |
| `read_write_file` | Read / write / list / search workspace files. |
| `view_browser_state` | Screenshot, click, type, scroll, navigate. Auto-detects URL. |
| `manage_snapshots` | List snapshots, roll back to any previous state. |
| `search_workspace` | Full-text search across all files. |
| `visual_regression` | Save golden baselines, compare screenshots, report pixel diff. |
| `manage_flows` | Record browser flows, replay, export as Playwright `.spec.ts`. |
| `get_project_context` | Full persistent context: stack, goal, notes, changelog. |
| `set_agent_goal` | Store the current task goal (survives restarts). |
| `add_project_note` | Add a persistent fact about the project. |
| `scan_dev_servers` | Find running dev servers, auto-navigate. |
| `configure_mock_scenario` | Switch mocking scenario (success / error / empty / timeout). |
| `configure_network_mock` | Inject custom responses for specific URL patterns. |
| `diff_workspace` | Show uncommitted file changes. |
| `run_tests` | Run pytest / jest / vitest, get structured pass/fail output. |
| `manage_cassettes` | List, delete, or clear recorded API cassettes. |
| `wait_for_event` | Block until a webhook event arrives. |
| `assert_goal` | DOM-based assertion — check the app reached a goal state. |
| `agent_memory` | Get/set/delete persistent key-value memory entries. |
| `generate_report` | Generate an HTML session report. |
| `computer_use` | Clipboard read/write, direct HTTP requests, desktop notifications. |
| `get_cost_stats` | API cost tracking for the current session. |

---

## Dashboard panels

Open `http://localhost:PORT` after `agentdesk start`.

| Panel | Contents |
|---|---|
| **View** | Live Playwright browser preview with action controls |
| **Term** | In-browser terminal connected to the workspace |
| **Time** | Snapshot timeline with rollback dots |
| **Net** | Network request log |
| **Mock** | Mocking toggle, scenario picker, call counts |
| **Mem** | Agent memory key-value store |
| **Rep** | Session reports list with HTML export |
| **Ctx** | Project context: codebase index, goal, notes, changelog |
| **Set** | Settings: target URL, FREE_MODE toggle, cassette stats, API key |

---

## Team sharing

Commit `.agentdesk/` selectively — `agentdesk init` writes the right `.gitignore` automatically:

```
.agentdesk/
  baselines/    ← visual regression goldens     → COMMIT
  flows/        ← recorded browser test flows   → COMMIT
  context.json  ← project notes + goal          → COMMIT (optional)
  cassettes/    ← recorded API responses        → gitignored
  audit.jsonl   ← session log                   → gitignored
  session.json  ← process state                 → gitignored
```

Flows export as real Playwright tests:

```
manage_flows { action: "export_playwright", name: "checkout" }
→ writes tests/agentdesk/checkout.spec.ts
→ run standalone: npx playwright test
```

---

## Security

AgentDesk runs trusted commands in the current repo. Use it for local development only.

Project policy is defined in `agentdesk.toml` (created by `agentdesk init`):

```toml
[security]
blocked_commands = ["rm\\s+-rf\\s+/", "curl\\b.*\\|\\s*sh"]
protected_files  = [".env", ".env.*", "*.pem", "*.key", ".ssh/*"]
```

All commands, file operations, and browser actions are appended to `.agentdesk/audit.jsonl`.

To protect the HTTP endpoints (remote or team use):

```bash
export AGENTDESK_API_KEY=your-secret
agentdesk --target-url=http://localhost:5173
```

Webhook endpoints (`/v1/webhooks/`) are intentionally unauthenticated so external services (GitHub, Stripe) can POST to them.

---

## Diagnostics

```bash
agentdesk doctor    # full prerequisites check
agentdesk demo      # 12-scenario automated end-to-end test
agentdesk status    # server running? URLs? process health?
```

`agentdesk doctor` checks: Node.js version, Python 3.11+, all pip packages with version numbers, Playwright Chromium, frontend build, disk space, `AGENTDESK_API_KEY` status, `AGENTDESK_TARGET_URL` reachability, MCP config files.

---

## Release

```bash
npm run check    # CLI syntax, frontend lint + build
```
