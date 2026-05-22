# AgentDesk — Context for Claude Code

AgentDesk is running as your MCP server. It gives you direct access to the workspace filesystem, a Playwright browser connected to the running app, a command sandbox with automatic rollback, full-text search, visual regression baselines, a cross-session observation log, test flow recording, and configurable network mocks. Use these tools actively — they close the feedback gap between writing code and knowing it works.

## Tools available

| Tool | When to use |
|---|---|
| `execute_command` | Run builds, tests, installs, scripts. Creates a snapshot automatically. Returns a screenshot if the app is live. |
| `read_write_file` | Read/write/list/delete workspace files. Always `read` before editing. |
| `view_browser_state` | Take screenshots, click, type, scroll in the real browser. Use after every UI change. |
| `manage_snapshots` | List snapshots, roll back if a command broke something. |
| `search_workspace` | Find symbols, strings, or patterns across all files. |
| `get_cost_stats` | Check mock API token spend this session. |
| `visual_regression` | Save golden baselines, compare screenshots, get pixel diff images. |
| `observations` | Query the cross-session log of every browser action ever taken on this project. |
| `manage_flows` | Record browser interaction sequences and replay them as automated tests. |
| `configure_network_mock` | Intercept specific API calls and return custom responses — no code changes needed. |
| `check_target_url` | Verify the app is reachable; auto-detects running dev servers if it isn't. |

## Core workflow

1. **Read before writing** — always call `read_write_file { action: read }` before proposing an edit.
2. **Build, then see** — `execute_command` returns an automatic screenshot if the app is live. No extra tool call needed after a successful build.
3. **Interact to verify** — use `click`, `type`, `scroll` to drive the app through real flows, not just look at it.
4. **Roll back bad states** — `manage_snapshots { action: list }` then `{ action: rollback, snapshot_id: "<hash>" }`. Clean slate, no `git reset`.
5. **Search before reading** — `search_workspace` is faster than reading files one by one.

## Visual testing loop

```
write code → execute_command → [auto screenshot returned]
           ↓ broken?                    ↓ looks wrong?
   manage_snapshots (rollback)    view_browser_state (click / interact)
```

Never mark a UI task done without a confirming screenshot.

## Visual regression workflow

```
1. visual_regression { action: save_baseline, url: "..." }  ← set golden state
2. make changes
3. visual_regression { action: compare, url: "..." }        ← get pixel diff image
   → "regression" if >2% pixels changed, "ok" otherwise
```

## Responsive testing

```
view_browser_state { action: screenshot_responsive }
→ returns desktop (1440px), tablet (768px), mobile (390px) screenshots in one call
```

## Accessibility check

```
view_browser_state { action: screenshot_a11y }
→ returns screenshot + a11y_violations list (missing labels, alt text, button names…)
```

## Watch mode (async UI states)

```
view_browser_state { action: watch, timeout_ms: 3000 }
→ polls every 500ms, returns only frames where the DOM changed
→ use for: loading states, animations, WebSocket updates, toasts
```

## Test flow recording

```
1. manage_flows { action: start_recording, name: "checkout", base_url: "..." }
2. manage_flows { action: record_step, step_action: "click", selector: ".add-to-cart" }
3. manage_flows { action: record_step, step_action: "click", selector: ".checkout" }
4. manage_flows { action: stop_recording }
5. manage_flows { action: replay, name: "checkout" }
   → returns pass/fail + screenshot per step
6. manage_flows { action: export_playwright, name: "checkout" }
   → writes tests/agentdesk/checkout.spec.ts — a real Playwright test that lives in the repo
   → survives independently of AgentDesk; run with: npx playwright test
```

Flows and baselines are committed to git under `.agentdesk/` — the whole team benefits.

## Network mocking (test error/edge states)

```
configure_network_mock { action: add, pattern: "/api/payment", status: 500, body: { error: "card_declined" } }
→ all requests to URLs containing "/api/payment" return 500 card_declined
→ test your error UI without touching the backend
configure_network_mock { action: clear }  ← remove all rules
```

## Cross-session observation log

```
observations { action: query, url: "/checkout" }       ← what did I see on this route?
observations { action: query, only_errors: true }      ← sessions with JS errors
observations { action: query, only_regressions: true } ← sessions with visual regressions
```

## Playwright actions reference

```
screenshot          — capture current state
screenshot_responsive — desktop + tablet + mobile in one call
screenshot_element  — crop to a CSS selector
screenshot_a11y     — screenshot + accessibility violations
dom_snapshot        — structured interactive elements (no screenshot)
watch               — capture DOM-change frames over time
navigate            — load a URL
click               — click by CSS selector
click_xy            — click by pixel coordinates
type                — type text (click field first)
keypress            — send a key (Enter, Escape, Tab…)
scroll              — scroll by scroll_y pixels
hover               — hover (reveals tooltips/dropdowns)
select              — choose a <select> option
wait                — wait for selector or timeout
reload              — refresh the page
```

## Guardrails

Commands that touch `.env`, SSH keys, or certificates are blocked by `agentdesk.toml`. Adjust the command rather than bypassing the policy.
