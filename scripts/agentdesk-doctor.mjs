#!/usr/bin/env node
/**
 * agentdesk doctor — checks all prerequisites and reports what's missing.
 * Run: npx agentdesk doctor  OR  node scripts/agentdesk-doctor.mjs
 */

import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, statfsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))

const PASS  = '\x1b[32m✔\x1b[0m'
const FAIL  = '\x1b[31m✘\x1b[0m'
const WARN  = '\x1b[33m!\x1b[0m'
const BOLD  = (s) => `\x1b[1m${s}\x1b[0m`
const DIM   = (s) => `\x1b[2m${s}\x1b[0m`

let allOk = true

function check(label, ok, detail = '', fix = '') {
  const icon = ok ? PASS : FAIL
  if (!ok) allOk = false
  process.stdout.write(`  ${icon}  ${label}`)
  if (detail) process.stdout.write(`  ${DIM(detail)}`)
  process.stdout.write('\n')
  if (!ok && fix) process.stdout.write(`       ${WARN}  ${fix}\n`)
}

function warn(label, detail = '', note = '') {
  process.stdout.write(`  ${WARN}  ${label}`)
  if (detail) process.stdout.write(`  ${DIM(detail)}`)
  process.stdout.write('\n')
  if (note) process.stdout.write(`       ${DIM(note)}\n`)
}

function run(cmd, args) {
  return spawnSync(cmd, args, { encoding: 'utf-8', shell: process.platform === 'win32' })
}

function versionOf(cmd, args = ['--version']) {
  const r = run(cmd, args)
  if (r.status !== 0) return null
  return (r.stdout || r.stderr || '').trim().split('\n')[0]
}

function parseVersion(str) {
  const m = (str || '').match(/(\d+)\.(\d+)/)
  if (!m) return [0, 0]
  return [parseInt(m[1], 10), parseInt(m[2], 10)]
}

process.stdout.write(`\n${BOLD('AgentDesk Doctor')}\n`)
process.stdout.write(`${DIM('Checking prerequisites for AgentDesk...')}\n\n`)

// ── Node.js ─────────────────────────────────────────────────────────────────
process.stdout.write(`${BOLD('Node.js')}\n`)
const nodeVer = process.version
const [nodeMaj] = parseVersion(nodeVer)
check(
  `Node.js ${nodeVer}`,
  nodeMaj >= 20,
  '',
  nodeMaj < 20 ? 'Upgrade to Node.js 20+: https://nodejs.org' : '',
)

// ── Python ───────────────────────────────────────────────────────────────────
process.stdout.write(`\n${BOLD('Python')}\n`)

const pythonCandidates = process.platform === 'win32'
  ? ['py', 'python', 'python3']
  : ['python3', 'python']

let pythonCmd = null
let pythonVersion = null

for (const candidate of pythonCandidates) {
  const ver = versionOf(candidate)
  if (ver) {
    const [maj, min] = parseVersion(ver)
    if (maj === 3 && min >= 11) {
      pythonCmd = candidate
      pythonVersion = ver
      break
    }
  }
}

if (pythonCmd) {
  check(`Python 3.11+ found as '${pythonCmd}'`, true, pythonVersion)
} else {
  // Check if Python exists but is too old
  let foundOld = null
  for (const candidate of pythonCandidates) {
    const ver = versionOf(candidate)
    if (ver) { foundOld = `${candidate}: ${ver}`; break }
  }

  let fixMsg
  if (process.platform === 'win32') {
    fixMsg = 'Install Python 3.11+: https://www.python.org/downloads/  or  winget install Python.Python.3.11'
  } else if (process.platform === 'darwin') {
    fixMsg = 'Install Python 3.11+: brew install python@3.11  or  https://www.python.org/downloads/'
  } else {
    fixMsg = 'Install Python 3.11+: sudo apt install python3.11  or  https://www.python.org/downloads/'
  }

  check(
    `Python 3.11+${foundOld ? ` (found ${foundOld} — too old)` : ' (not found)'}`,
    false,
    '',
    fixMsg,
  )
}

// ── pip packages (with version numbers) ──────────────────────────────────────
if (pythonCmd) {
  process.stdout.write(`\n${BOLD('Python packages')}\n`)
  const REQUIRED_PACKAGES = ['fastapi', 'uvicorn', 'playwright', 'mcp', 'pydantic_settings', 'pillow', 'numpy', 'aiohttp', 'httpx']
  const freezeResult = run(pythonCmd, ['-m', 'pip', 'freeze'])
  const installedMap = {}  // normalised-name → version string
  for (const line of (freezeResult.stdout || '').split('\n')) {
    const parts = line.trim().split('==')
    if (parts.length >= 2) {
      const key = parts[0].toLowerCase().replace(/-/g, '_')
      installedMap[key] = parts[1]
    }
  }

  for (const pkg of REQUIRED_PACKAGES) {
    const key = pkg.toLowerCase().replace(/-/g, '_')
    const ver = installedMap[key]
    check(
      pkg,
      !!ver,
      ver ? `v${ver}` : '',
      ver ? '' : `Run: ${pythonCmd} -m pip install -r packages/backend/requirements.txt`,
    )
  }
}

// ── Playwright Chromium ───────────────────────────────────────────────────────
if (pythonCmd) {
  process.stdout.write(`\n${BOLD('Playwright Chromium')}\n`)
  const playwrightCheck = run(pythonCmd, ['-m', 'playwright', 'install', '--dry-run', 'chromium'])
  const alreadyInstalled = playwrightCheck.status === 0 && !(playwrightCheck.stdout || '').includes('to be installed')
  check(
    'Chromium browser',
    alreadyInstalled,
    alreadyInstalled ? 'installed' : 'not installed',
    alreadyInstalled ? '' : `Run: ${pythonCmd} -m playwright install chromium`,
  )
}

// ── Frontend ──────────────────────────────────────────────────────────────────
process.stdout.write(`\n${BOLD('Frontend')}\n`)
const frontendNodeModules = join(appRoot, 'packages', 'frontend', 'node_modules')
const frontendDist = join(appRoot, 'packages', 'frontend', 'dist')
check('node_modules', existsSync(frontendNodeModules), '', 'Run: npm --prefix packages/frontend install')
check('dist/ (built)', existsSync(frontendDist), '', 'Run: npm --prefix packages/frontend run build')

// ── Disk space ───────────────────────────────────────────────────────────────
process.stdout.write(`\n${BOLD('Disk space')}\n`)
{
  const cwd = process.env.INIT_CWD ?? process.cwd()
  const agentdeskDir = join(cwd, '.agentdesk')
  const checkPath = existsSync(agentdeskDir) ? agentdeskDir : cwd

  let freeGB = null
  try {
    // statfsSync is available in Node 19+; fall back gracefully
    const stats = statfsSync(checkPath)
    freeGB = (stats.bfree * stats.bsize) / (1024 ** 3)
  } catch {
    // statfsSync may not exist on Windows Node 18 — skip silently
  }

  if (freeGB !== null) {
    const freeStr = freeGB.toFixed(1) + ' GB'
    check(
      'Available disk space',
      freeGB >= 0.5,
      freeStr,
      freeGB < 0.5 ? 'Less than 500 MB free — cassettes and screenshots may fail.' : '',
    )
    if (freeGB < 2 && freeGB >= 0.5) {
      warn('Disk space is low', freeStr, 'Less than 2 GB free. Cassette recording will consume space.')
    }
  } else {
    warn('Disk space check skipped', '', 'statfsSync not available on this Node/platform')
  }
}

// ── Environment / mode flags ──────────────────────────────────────────────────
process.stdout.write(`\n${BOLD('Environment')}\n`)
{
  const apiKey   = process.env.AGENTDESK_API_KEY   ?? ''
  const freeMode = process.env.AGENTDESK_FREE_MODE  ?? ''
  const recMode  = process.env.AGENTDESK_RECORD_MODE ?? ''
  const casMode  = process.env.AGENTDESK_CASSETTE_MODE ?? ''
  const targetUrl= process.env.AGENTDESK_TARGET_URL ?? ''

  if (apiKey) {
    check('AGENTDESK_API_KEY set', true, `${apiKey.slice(0, 6)}…`)
  } else {
    warn('AGENTDESK_API_KEY not set', '', 'HTTP endpoints are unprotected (fine for local dev)')
  }

  if (freeMode === 'true' || freeMode === '1') {
    check('FREE_MODE active', true, 'mocking=on cassette-replay=on (zero API cost)')
  } else {
    warn('FREE_MODE not active', '', 'Set AGENTDESK_FREE_MODE=true for zero-cost local dev')
  }

  if (recMode === 'true' || recMode === '1') {
    warn('RECORD_MODE active', '', 'Real API calls will be proxied and cassettes saved')
  }
  if (casMode === 'true' || casMode === '1') {
    check('CASSETTE_MODE active', true, 'pre-recorded cassettes will be replayed')
  }

  if (targetUrl) {
    check('AGENTDESK_TARGET_URL set', true, targetUrl)
    // Reachability check (async via Node built-in fetch, Node 18+)
    try {
      const ctrl = new AbortController()
      const tid   = setTimeout(() => ctrl.abort(), 3000)
      const r     = await fetch(targetUrl, { signal: ctrl.signal, method: 'HEAD' }).catch(() => null)
      clearTimeout(tid)
      if (r && r.ok) {
        check(`Target URL reachable`, true, `${targetUrl}  →  HTTP ${r.status}`)
      } else {
        const status = r ? r.status : 'no response'
        warn(`Target URL unreachable (${status})`, targetUrl, 'Start your app before running the agent')
      }
    } catch {
      warn('Target URL check failed', targetUrl, 'fetch() not available — Node 18+ required for this check')
    }
  } else {
    warn('AGENTDESK_TARGET_URL not set', '', 'Pass --target-url=http://localhost:5173 when starting')
  }
}

// ── MCP config ────────────────────────────────────────────────────────────────
process.stdout.write(`\n${BOLD('MCP config (current directory)')}\n`)
const cwd = process.env.INIT_CWD ?? process.cwd()
const cursorMcp = join(cwd, '.cursor', 'mcp.json')
const vscodeSettings = join(cwd, '.vscode', 'cline_mcp_settings.json')
const claudeMd = join(cwd, 'CLAUDE.md')

if (existsSync(cursorMcp)) {
  check('Cursor .cursor/mcp.json', true, cursorMcp)
} else {
  warn('Cursor .cursor/mcp.json not found', '', 'Run: agentdesk init --target-url=http://localhost:5173')
}

if (existsSync(vscodeSettings)) {
  check('VS Code cline_mcp_settings.json', true, vscodeSettings)
} else {
  warn('VS Code cline_mcp_settings.json not found', '', 'Run: agentdesk init --ide=vscode')
}

if (existsSync(claudeMd)) {
  const content = readFileSync(claudeMd, 'utf-8')
  check('CLAUDE.md with AgentDesk section', content.includes('AgentDesk MCP'), '', 'Run: agentdesk init')
} else {
  warn('CLAUDE.md not found', '', 'Run: agentdesk init')
}

// ── Summary ───────────────────────────────────────────────────────────────────
process.stdout.write('\n')
if (allOk) {
  process.stdout.write(`${PASS}  ${BOLD('All checks passed.')} AgentDesk is ready to run.\n\n`)
  process.stdout.write(`  Start:     ${DIM('agentdesk --target-url=http://localhost:5173')}\n`)
  process.stdout.write(`  MCP only:  ${DIM('agentdesk init  (then use Cursor or Claude Code)')}\n`)
} else {
  process.stdout.write(`${FAIL}  ${BOLD('Some checks failed.')} Fix the issues above, then run ${DIM('agentdesk doctor')} again.\n`)
}
process.stdout.write('\n')

process.exit(allOk ? 0 : 1)
