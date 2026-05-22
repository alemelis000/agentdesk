#!/usr/bin/env node
/**
 * agentdesk agent — starts the MCP server in isolated agent-sandbox mode.
 *
 * Differences from `agentdesk mcp`:
 *   • --isolated is ON by default (workspace is copied to a session directory)
 *   • --browser-profile selects the browser context preset (web / research / automation / dev)
 *   • --max-tool-calls and --max-duration can be set to enforce limits
 *   • The TUI dashboard is shown automatically in stderr
 *
 * Usage:
 *   agentdesk agent [options]
 *
 * Options:
 *   --project=PATH           Project directory (default: cwd)
 *   --target-url=URL         URL of the running app
 *   --browser-profile=NAME   dev | web | research | automation  (default: web)
 *   --no-isolated            Disable workspace isolation
 *   --max-tool-calls=N       Kill session after N tool calls
 *   --max-duration=N         Kill session after N seconds
 *   --no-tui                 Suppress the live terminal dashboard
 *   --free-mode              Auto-enable mocking + cassette replay (zero API cost)
 *   --record-mode            Record real API responses as cassettes on first call
 *   --cassette-mode          Replay recorded cassettes (no real API calls)
 */

import { spawn, spawnSync } from 'node:child_process'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))

// ── Parse args ────────────────────────────────────────────────────────────────
const rawArgs = process.argv.slice(2)

const projectArg    = rawArgs.find((a) => a.startsWith('--project='))?.split('=')[1]
const targetUrlArg  = rawArgs.find((a) => a.startsWith('--target-url='))?.split('=')[1]
const profileArg    = rawArgs.find((a) => a.startsWith('--browser-profile='))?.split('=')[1] ?? 'web'
const maxCallsArg   = rawArgs.find((a) => a.startsWith('--max-tool-calls='))?.split('=')[1]
const maxDurArg     = rawArgs.find((a) => a.startsWith('--max-duration='))?.split('=')[1]
const noIsolated    = rawArgs.includes('--no-isolated')
const noTui         = rawArgs.includes('--no-tui')
const freeMode      = rawArgs.includes('--free-mode')
const recordMode    = rawArgs.includes('--record-mode')
const cassetteMode  = rawArgs.includes('--cassette-mode')

const projectDir = resolve(projectArg ?? process.env.AGENTDESK_PROJECT_DIR ?? process.env.INIT_CWD ?? process.cwd())
const VALID_PROFILES = new Set(['dev', 'web', 'research', 'automation'])

if (!VALID_PROFILES.has(profileArg)) {
  process.stderr.write(`agentdesk agent: unknown --browser-profile="${profileArg}". Valid: dev, web, research, automation\n`)
  process.exit(1)
}

// ── Python detection ──────────────────────────────────────────────────────────
function parsePythonVersion(str) {
  const m = (str || '').match(/(\d+)\.(\d+)/)
  return m ? [parseInt(m[1], 10), parseInt(m[2], 10)] : [0, 0]
}

function findPython() {
  const candidates = process.platform === 'win32' ? ['py', 'python', 'python3'] : ['python3', 'python']
  for (const candidate of candidates) {
    const r = spawnSync(candidate, ['--version'], { encoding: 'utf-8', shell: process.platform === 'win32' })
    if (r.status !== 0) continue
    const [maj, min] = parsePythonVersion((r.stdout || r.stderr || '').trim())
    if (maj === 3 && min >= 11) return candidate
  }
  return null
}

const python = findPython()
if (!python) {
  process.stderr.write('agentdesk agent: Python 3.11+ not found. Run `agentdesk doctor` to diagnose.\n')
  process.exit(1)
}

// ── Build environment ─────────────────────────────────────────────────────────
const env = {
  ...process.env,
  AGENTDESK_PROJECT_DIR: projectDir,
  AGENTDESK_ENABLE_HOST_SUBPROCESS: 'true',
  AGENTDESK_BROWSER_PROFILE: profileArg,
  ...(noIsolated    ? {} : { AGENTDESK_ISOLATED: 'true' }),
  ...(targetUrlArg  ? { AGENTDESK_TARGET_URL: targetUrlArg } : {}),
  ...(maxCallsArg   ? { AGENTDESK_MAX_TOOL_CALLS: maxCallsArg } : {}),
  ...(maxDurArg     ? { AGENTDESK_MAX_DURATION: maxDurArg } : {}),
  ...(freeMode      ? { AGENTDESK_FREE_MODE: 'true' } : {}),
  ...(recordMode    ? { AGENTDESK_RECORD_MODE: 'true' } : {}),
  ...(cassetteMode  ? { AGENTDESK_CASSETTE_MODE: 'true' } : {}),
}

// ── Print startup banner to stderr ────────────────────────────────────────────
const BOLD  = (s) => `\x1b[1m${s}\x1b[0m`
const GREEN = (s) => `\x1b[32m${s}\x1b[0m`
const DIM   = (s) => `\x1b[2m${s}\x1b[0m`
const CYAN  = (s) => `\x1b[36m${s}\x1b[0m`

process.stderr.write('\n')
process.stderr.write(BOLD('AgentDesk Agent Sandbox\n'))
process.stderr.write(`  ${CYAN('Profile')}       ${profileArg}\n`)
process.stderr.write(`  ${CYAN('Isolated')}      ${noIsolated ? 'no' : GREEN('yes')}\n`)
process.stderr.write(`  ${CYAN('Project')}       ${DIM(projectDir)}\n`)
if (targetUrlArg)  process.stderr.write(`  ${CYAN('Target URL')}    ${DIM(targetUrlArg)}\n`)
if (maxCallsArg)   process.stderr.write(`  ${CYAN('Max calls')}     ${maxCallsArg}\n`)
if (maxDurArg)     process.stderr.write(`  ${CYAN('Max duration')}  ${maxDurArg}s\n`)
if (freeMode)      process.stderr.write(`  ${GREEN('FREE MODE')}      mocking=on scenario=success cassette-replay=on\n`)
if (recordMode)    process.stderr.write(`  ${CYAN('Record mode')}   cassettes will be recorded from real API calls\n`)
if (cassetteMode)  process.stderr.write(`  ${CYAN('Cassette mode')} replaying recorded API responses\n`)
process.stderr.write('\n')

if (!noTui) {
  process.stderr.write(`${DIM('Run in a second terminal to watch the agent live:')}\n`)
  process.stderr.write(`  ${DIM('agentdesk watch --project=' + projectDir)}\n\n`)
}

// ── Start MCP server (stdin/stdout = MCP protocol, stderr = diagnostics) ──────
const mcp = spawn(python, ['-m', 'app.mcp_stdio'], {
  cwd: join(appRoot, 'packages', 'backend'),
  shell: process.platform === 'win32',
  stdio: 'inherit',
  env,
})

mcp.once('exit', (code) => process.exit(code ?? 0))
