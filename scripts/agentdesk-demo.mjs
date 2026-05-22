#!/usr/bin/env node
/**
 * agentdesk demo — self-running demo that starts the backend, exercises the
 * key MCP tools via HTTP, and prints a live pass/fail report.
 *
 * Usage:
 *   agentdesk-demo [--project=PATH] [--port=8080] [--no-browser]
 *
 * What it does (≈30 seconds):
 *   1. Starts the AgentDesk backend in FREE_MODE (zero API cost, no real browser)
 *   2. Waits for the health endpoint to respond
 *   3. Runs 12 demo scenarios via the REST API
 *   4. Prints a formatted summary table
 *   5. Exits 0 if all scenarios pass, 1 if any fail
 */

import { spawn, spawnSync } from 'node:child_process'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { setTimeout as sleep } from 'node:timers/promises'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))

// ── ANSI helpers ──────────────────────────────────────────────────────────────
const BOLD   = (s) => `\x1b[1m${s}\x1b[0m`
const DIM    = (s) => `\x1b[2m${s}\x1b[0m`
const GREEN  = (s) => `\x1b[32m${s}\x1b[0m`
const RED    = (s) => `\x1b[31m${s}\x1b[0m`
const YELLOW = (s) => `\x1b[33m${s}\x1b[0m`
const CYAN   = (s) => `\x1b[36m${s}\x1b[0m`
const PASS   = GREEN('✔')
const FAIL   = RED('✘')
const SKIP   = YELLOW('–')

// ── Arg parsing ───────────────────────────────────────────────────────────────
const rawArgs  = process.argv.slice(2)
const portArg  = rawArgs.find((a) => a.startsWith('--port='))?.split('=')[1] ?? '8080'
const projArg  = rawArgs.find((a) => a.startsWith('--project='))?.split('=')[1]
const noBrows  = rawArgs.includes('--no-browser')
const PORT     = parseInt(portArg, 10)
const BASE_URL = `http://127.0.0.1:${PORT}`
const projectDir = resolve(projArg ?? process.env.AGENTDESK_PROJECT_DIR ?? process.cwd())

// ── Python detection ──────────────────────────────────────────────────────────
function findPython() {
  const candidates = process.platform === 'win32' ? ['py', 'python', 'python3'] : ['python3', 'python']
  for (const c of candidates) {
    const r = spawnSync(c, ['--version'], { encoding: 'utf-8', shell: process.platform === 'win32' })
    if (r.status !== 0) continue
    const m = (r.stdout || r.stderr || '').match(/(\d+)\.(\d+)/)
    if (m && parseInt(m[1]) === 3 && parseInt(m[2]) >= 11) return c
  }
  return null
}

// ── HTTP helpers ──────────────────────────────────────────────────────────────
async function api(method, path, body) {
  const url = `${BASE_URL}${path}`
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
  }
  if (body !== undefined) opts.body = JSON.stringify(body)
  const res = await fetch(url, opts)
  let data
  try { data = await res.json() } catch { data = null }
  return { status: res.status, data }
}

async function waitForServer(maxMs = 30_000) {
  const t0 = Date.now()
  while (Date.now() - t0 < maxMs) {
    try {
      const r = await fetch(`${BASE_URL}/health`, { signal: AbortSignal.timeout(1000) })
      if (r.ok) return true
    } catch {/* not ready yet */}
    await sleep(500)
  }
  return false
}

// ── Demo scenarios ────────────────────────────────────────────────────────────
const results = []
let serverProc = null

async function scenario(name, fn) {
  const t0 = performance.now()
  try {
    const detail = await fn()
    const ms = Math.round(performance.now() - t0)
    results.push({ name, ok: true, detail: detail ?? '', ms })
    process.stdout.write(`  ${PASS}  ${name}  ${DIM(`${ms}ms`)}\n`)
  } catch (err) {
    const ms = Math.round(performance.now() - t0)
    results.push({ name, ok: false, detail: err.message ?? String(err), ms })
    process.stdout.write(`  ${FAIL}  ${name}  ${DIM(`${ms}ms`)}\n`)
    process.stdout.write(`       ${DIM(err.message ?? err)}\n`)
  }
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg)
}

// ── Main ──────────────────────────────────────────────────────────────────────
process.stdout.write(`\n${BOLD('AgentDesk Demo')}\n`)
process.stdout.write(`${DIM('Spinning up a local sandbox in FREE_MODE (no API cost)...')}\n\n`)

// 1 · Find Python
const python = findPython()
if (!python) {
  process.stderr.write(`${RED('Error:')} Python 3.11+ not found. Run ${CYAN('agentdesk doctor')} to diagnose.\n`)
  process.exit(1)
}

// 2 · Start backend (no browser needed for demo)
const env = {
  ...process.env,
  AGENTDESK_PROJECT_DIR : projectDir,
  AGENTDESK_PORT        : String(PORT),
  AGENTDESK_FREE_MODE   : 'true',
  AGENTDESK_SANDBOX_MODE: 'demo',          // skip Playwright launch
}

serverProc = spawn(
  python,
  ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(PORT), '--log-level', 'warning'],
  {
    cwd  : join(appRoot, 'packages', 'backend'),
    shell: process.platform === 'win32',
    stdio: ['ignore', 'pipe', 'pipe'],
    env,
  }
)

// Relay backend stderr so fatal errors are visible
serverProc.stderr.on('data', (d) => {
  const line = d.toString().trimEnd()
  if (line.includes('ERROR') || line.includes('Traceback') || line.includes('Error:')) {
    process.stderr.write(`${DIM('[backend]')} ${line}\n`)
  }
})

// Ensure server is killed on exit
function cleanup() {
  if (serverProc && !serverProc.killed) {
    try { serverProc.kill() } catch {/* ignore */}
  }
}
process.on('exit', cleanup)
process.on('SIGINT', () => { cleanup(); process.exit(130) })
process.on('SIGTERM', () => { cleanup(); process.exit(143) })

// 3 · Wait for readiness
process.stdout.write(`  Waiting for server on port ${PORT}...\n`)
const ready = await waitForServer(35_000)
if (!ready) {
  cleanup()
  process.stderr.write(`\n${RED('Error:')} Server did not start within 35s.\n`)
  process.exit(1)
}
process.stdout.write(`  ${PASS}  Server ready at ${CYAN(BASE_URL)}\n\n`)

// 4 · Run scenarios
process.stdout.write(`${BOLD('Running demo scenarios')}\n`)

await scenario('Health check', async () => {
  const { status, data } = await api('GET', '/health')
  assert(status === 200, `Expected 200, got ${status}`)
  assert(data?.status === 'ok', `Unexpected body: ${JSON.stringify(data)}`)
  return `status=${data.status} mode=${data.sandbox_mode ?? 'unknown'}`
})

await scenario('List workspace files', async () => {
  const { status, data } = await api('GET', '/v1/workspace/files')
  assert(status === 200, `Expected 200, got ${status}`)
  assert(Array.isArray(data?.files) || data?.files !== undefined, 'No files key')
  return `ok`
})

await scenario('Write a file', async () => {
  const { status, data } = await api('POST', '/v1/workspace/files', {
    path: 'agentdesk-demo-test.txt',
    content: `AgentDesk demo — written at ${new Date().toISOString()}`,
  })
  assert(status === 200 || status === 201, `Expected 2xx, got ${status}`)
  return 'agentdesk-demo-test.txt created'
})

await scenario('Read the file back', async () => {
  const { status, data } = await api('GET', '/v1/workspace/files/agentdesk-demo-test.txt')
  assert(status === 200, `Expected 200, got ${status}`)
  assert(typeof data?.content === 'string', 'No content in response')
  assert(data.content.includes('AgentDesk demo'), 'Content mismatch')
  return `${data.content.length} bytes`
})

await scenario('Enable mocking', async () => {
  const { status, data } = await api('POST', '/v1/mocking/toggle', { enabled: true })
  assert(status === 200, `Expected 200, got ${status}`)
  return `enabled=${data?.enabled}`
})

await scenario('Set mock scenario → success', async () => {
  const { status, data } = await api('POST', '/v1/mocking/scenario', { scenario: 'success' })
  assert(status === 200, `Expected 200, got ${status}`)
  assert(data?.scenario === 'success', `Unexpected scenario: ${data?.scenario}`)
  return `scenario=${data.scenario}`
})

await scenario('OpenAI mock endpoint responds', async () => {
  const { status, data } = await api('POST', '/v1/mock/openai/v1/chat/completions', {
    model: 'gpt-4o',
    messages: [{ role: 'user', content: 'ping' }],
  })
  assert(status === 200, `Expected 200, got ${status}`)
  assert(data?.choices || data?.id, `Unexpected body: ${JSON.stringify(data)}`)
  return `choices=${data.choices?.length ?? 0}`
})

await scenario('Anthropic mock endpoint responds', async () => {
  const { status, data } = await api('POST', '/v1/mock/anthropic/v1/messages', {
    model: 'claude-opus-4-5',
    messages: [{ role: 'user', content: 'ping' }],
    max_tokens: 100,
  })
  assert(status === 200, `Expected 200, got ${status}`)
  assert(data?.content || data?.id, `Unexpected body: ${JSON.stringify(data)}`)
  return `id=${data.id ?? 'ok'}`
})

await scenario('Agent memory: set + get', async () => {
  await api('PUT', '/v1/memory', { key: 'demo_key', value: 'hello_agentdesk' })
  const { status, data } = await api('GET', '/v1/memory')
  assert(status === 200, `Expected 200, got ${status}`)
  const entries = data?.entries ?? data
  const found = Array.isArray(entries)
    ? entries.some((e) => e.key === 'demo_key')
    : data?.demo_key !== undefined
  assert(found, 'Memory key not found after SET')
  return 'demo_key stored and retrieved'
})

await scenario('Cassette stats', async () => {
  const { status, data } = await api('GET', '/v1/cassettes/stats')
  assert(status === 200, `Expected 200, got ${status}`)
  return `total=${data?.total_cassettes ?? 0} services=${data?.service_count ?? 0}`
})

await scenario('List MCP tools', async () => {
  const { status, data } = await api('GET', '/v1/mcp/tools')
  assert(status === 200, `Expected 200, got ${status}`)
  assert(Array.isArray(data?.tools), 'tools is not an array')
  assert(data.tools.length >= 5, `Expected ≥5 tools, got ${data.tools.length}`)
  return `${data.tools.length} tools registered`
})

await scenario('MCP execute: view_browser (demo mode)', async () => {
  const { status, data } = await api('POST', '/v1/mcp/execute', {
    tool: 'view_browser',
    arguments: {},
  })
  // demo mode: browser not running, tool may return error — we just want HTTP 200
  assert(status === 200, `Expected 200, got ${status}`)
  return `ok (sandbox=demo)`
})

// 5 · Cleanup and summary
cleanup()

const passed = results.filter((r) => r.ok).length
const failed = results.filter((r) => !r.ok).length
const totalMs = results.reduce((s, r) => s + r.ms, 0)

process.stdout.write(`\n${BOLD('Results')}\n`)
process.stdout.write(`  ${GREEN(String(passed))} passed   ${failed > 0 ? RED(String(failed)) : DIM('0')} failed   ${DIM(totalMs + 'ms total')}\n\n`)

if (failed > 0) {
  process.stdout.write(`${BOLD('Failed scenarios')}\n`)
  for (const r of results.filter((r) => !r.ok)) {
    process.stdout.write(`  ${FAIL}  ${r.name}\n`)
    process.stdout.write(`       ${DIM(r.detail)}\n`)
  }
  process.stdout.write('\n')
  process.stdout.write(`${RED('Demo failed.')} Fix the issues above or run ${CYAN('agentdesk doctor')} to check prerequisites.\n\n`)
  process.exit(1)
} else {
  process.stdout.write(`${PASS}  ${BOLD('All scenarios passed!')} AgentDesk is working end-to-end.\n\n`)
  process.stdout.write(`${BOLD('Next steps')}\n`)
  process.stdout.write(`  Start the full sandbox:  ${DIM('agentdesk --target-url=http://localhost:5173')}\n`)
  process.stdout.write(`  Use with Claude Code:    ${DIM('agentdesk init  →  then open Claude Code')}\n`)
  process.stdout.write(`  Zero-cost local dev:     ${DIM('agentdesk --free-mode --target-url=...')}\n`)
  process.stdout.write(`  Record real API calls:   ${DIM('agentdesk --record-mode --target-url=...')}\n\n`)
  process.exit(0)
}
