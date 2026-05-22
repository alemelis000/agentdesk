#!/usr/bin/env node

import { spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:net'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))
const rawArgs = process.argv.slice(2)

// ── Help ──────────────────────────────────────────────────────────────────────
if (rawArgs.includes('--help') || rawArgs.includes('-h') || rawArgs[0] === 'help') {
  const BOLD  = (s) => `\x1b[1m${s}\x1b[0m`
  const DIM   = (s) => `\x1b[2m${s}\x1b[0m`
  const CYAN  = (s) => `\x1b[36m${s}\x1b[0m`
  process.stdout.write(`
${BOLD('agentdesk')} — AI agent sandbox with MCP tools, browser, file workspace

${BOLD('USAGE')}
  agentdesk [command] [options]

${BOLD('COMMANDS')}
  ${CYAN('(no command)')}     Start the full sandbox (backend + frontend + browser)
  ${CYAN('init')}             Configure IDE MCP settings for the current project
  ${CYAN('status')}           Show whether the sandbox is running and its URLs
  ${CYAN('reset')}            Clear local session data (cassettes, memory, screenshots)
  ${CYAN('demo')}             Self-running 12-scenario end-to-end demo (no API cost)
  ${CYAN('doctor')}           Check prerequisites (Python, Playwright, disk space…)
  ${CYAN('mcp')}              Start the MCP stdio server (for Cursor / Claude Code)
  ${CYAN('agent')}            Start the MCP server in isolated agent-sandbox mode
  ${CYAN('watch')}            Live TUI dashboard showing agent activity
  ${CYAN('stop')}             Stop a running sandbox gracefully

${BOLD('START OPTIONS')}
  --target-url=URL    URL of your running app (e.g. http://localhost:5173)
  --target-cmd=CMD    Shell command to start your app automatically
  --project=PATH      Project directory (default: cwd)
  --port=N            Backend port (default: auto-detected near 3000)
  --no-open           Don't auto-open the browser
  --free-mode         Zero API cost: auto-enable mocking + cassette replay
  --record-mode       Record real API calls as cassettes on first call
  --cassette-mode     Replay recorded cassettes (no real API calls)
  --copy-sandbox      Copy workspace into an isolated sandbox directory
  --force-install     Re-install all dependencies even if cached

${BOLD('EXAMPLES')}
  ${DIM('agentdesk --target-url=http://localhost:5173')}
  ${DIM('agentdesk --free-mode --target-url=http://localhost:3001')}
  ${DIM('agentdesk init --target-url=http://localhost:5173 --ide=cursor')}
  ${DIM('agentdesk demo')}
  ${DIM('agentdesk doctor')}
  ${DIM('agentdesk status')}

`)
  process.exit(0)
}

// Delegate sub-commands
if (rawArgs[0] === 'init') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-init.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'doctor') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-doctor.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'mcp') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-mcp.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'agent') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-agent.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'watch') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-watch.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'demo') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-demo.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'stop') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-stop.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'smoke') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-smoke.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'status') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-status.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'reset') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-reset.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
if (rawArgs[0] === 'install') {
  const result = spawnSync(process.execPath, [join(appRoot, 'scripts', 'agentdesk-install.mjs'), ...rawArgs.slice(1)], {
    stdio: 'inherit', shell: process.platform === 'win32',
  })
  process.exit(result.status ?? 0)
}
const args = new Set(rawArgs)
const modeArg = process.argv.find((arg) => arg.startsWith('--mode='))
const mode = modeArg?.split('=')[1] ?? (args.has('--mode') ? process.argv[process.argv.indexOf('--mode') + 1] : 'host')
const projectArg = process.argv.find((arg) => arg.startsWith('--project='))
const projectDir = resolve(projectArg?.split('=')[1] ?? process.env.INIT_CWD ?? process.cwd())
const shouldOpenBrowser = !args.has('--no-open')
const shouldStartTarget = !args.has('--no-target')
const shouldCopySandbox = args.has('--copy-sandbox')
const forceInstall = args.has('--force-install')
const targetUrlArg = process.argv.find((arg) => arg.startsWith('--target-url='))?.split('=')[1]
const targetCmdArg = process.argv.find((arg) => arg.startsWith('--target-cmd='))?.split('=').slice(1).join('=')
const freeModeArg = args.has('--free-mode') || process.env.AGENTDESK_FREE_MODE === 'true'
const recordModeArg = args.has('--record-mode') || process.env.AGENTDESK_RECORD_MODE === 'true'
const cassetteModeArg = args.has('--cassette-mode') || process.env.AGENTDESK_CASSETTE_MODE === 'true'
const preferredPortArg = process.argv.find((a) => a.startsWith('--port='))?.split('=')[1]
const agentdeskDir = join(projectDir, '.agentdesk')
const cacheDir = join(agentdeskDir, 'cache')
const sessionFile = join(agentdeskDir, 'session.json')
const sandboxDir = join(projectDir, '.agentdesk', 'host-sandbox')
const sandboxWorkspace = join(sandboxDir, 'workspace')

const ignoredCopyNames = new Set(['.agentdesk', '.git', 'node_modules', 'dist', '__pycache__', '.pytest_cache', '.ruff_cache'])

const BOLD = (s) => `\x1b[1m${s}\x1b[0m`
const DIM  = (s) => `\x1b[2m${s}\x1b[0m`
const GREEN = (s) => `\x1b[32m${s}\x1b[0m`
const RED  = (s) => `\x1b[31m${s}\x1b[0m`

function log(message) {
  process.stdout.write(`${message}\n`)
}

function logStep(label) {
  process.stdout.write(`  ${DIM('→')} ${label}`)
}

function logDone(ms) {
  process.stdout.write(`  ${GREEN('✔')}  ${DIM(`${ms}ms`)}\n`)
}

function timer() {
  const start = Date.now()
  return () => Date.now() - start
}

function hashFiles(paths) {
  const hash = createHash('sha256')
  for (const path of paths) {
    if (existsSync(path)) hash.update(readFileSync(path))
  }
  return hash.digest('hex')
}

function cacheMarker(name) {
  return join(cacheDir, `${name}.json`)
}

function cacheIsValid(name, key) {
  if (forceInstall) return false
  try {
    return JSON.parse(readFileSync(cacheMarker(name), 'utf-8')).key === key
  } catch {
    return false
  }
}

function writeCache(name, key) {
  mkdirSync(cacheDir, { recursive: true })
  writeFileSync(cacheMarker(name), JSON.stringify({ key, updatedAt: new Date().toISOString() }, null, 2))
}

function writeSession(session) {
  mkdirSync(agentdeskDir, { recursive: true })
  writeFileSync(sessionFile, JSON.stringify(session, null, 2))
}

function run(command, commandArgs, options = {}) {
  const result = spawnSync(command, commandArgs, {
    cwd: options.cwd ?? appRoot,
    encoding: 'utf-8',
    shell: process.platform === 'win32',
    stdio: options.stdio ?? 'pipe',
    env: { ...process.env, ...options.env },
  })
  return result
}

function commandExists(command, versionArgs = ['--version']) {
  const result = run(command, versionArgs)
  return result.status === 0
}

function parsePythonVersion(str) {
  const m = (str || '').match(/(\d+)\.(\d+)/)
  return m ? [parseInt(m[1], 10), parseInt(m[2], 10)] : [0, 0]
}

function findPython() {
  const candidates = process.platform === 'win32'
    ? ['py', 'python', 'python3']
    : ['python3', 'python']

  for (const candidate of candidates) {
    const r = run(candidate, ['--version'])
    if (r.status !== 0) continue
    const verStr = (r.stdout || r.stderr || '').trim()
    const [maj, min] = parsePythonVersion(verStr)
    if (maj === 3 && min >= 11) return candidate
    // Found but too old — warn and keep looking
    log(`  ${RED('!')}  ${candidate} found (${verStr}) but Python 3.11+ is required.`)
  }

  // Nothing found — print OS-specific install instructions
  log('')
  log(RED('Python 3.11+ not found. Install it before running AgentDesk:'))
  if (process.platform === 'win32') {
    log('  winget install Python.Python.3.11')
    log('  or download from https://www.python.org/downloads/')
  } else if (process.platform === 'darwin') {
    log('  brew install python@3.11')
    log('  or download from https://www.python.org/downloads/')
  } else {
    log('  sudo apt install python3.11   (Debian/Ubuntu)')
    log('  sudo dnf install python3.11   (Fedora/RHEL)')
    log('  or download from https://www.python.org/downloads/')
  }
  log('')
  log(`After installing, run: ${DIM('agentdesk doctor')} to verify all prerequisites.`)
  log('')
  return null
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function isPortFree(port) {
  return new Promise((resolve) => {
    const server = createServer()
    server.once('error', () => resolve(false))
    server.once('listening', () => {
      server.close(() => resolve(true))
    })
    server.listen(port, '127.0.0.1')
  })
}

async function findFreePort(preferredPort) {
  for (let port = preferredPort; port < preferredPort + 50; port += 1) {
    if (await isPortFree(port)) return port
  }
  throw new Error(`No free port found near ${preferredPort}`)
}

async function waitForHealth(url, label) {
  for (let attempt = 1; attempt <= 60; attempt += 1) {
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {
      // retry
    }
    await wait(1000)
  }
  throw new Error(`${label} did not become ready at ${url}`)
}

function openBrowser(url) {
  if (!shouldOpenBrowser) return
  const opener =
    process.platform === 'win32'
      ? ['cmd', ['/c', 'start', '', url]]
      : process.platform === 'darwin'
        ? ['open', [url]]
        : ['xdg-open', [url]]
  spawn(opener[0], opener[1], { detached: true, stdio: 'ignore', shell: process.platform === 'win32' }).unref()
}

function packageJsonAt(directory) {
  const path = join(directory, 'package.json')
  if (!existsSync(path)) return null
  try {
    return JSON.parse(readFileSync(path, 'utf-8'))
  } catch {
    return null
  }
}

function hasDependency(pkg, name) {
  return Boolean(pkg?.dependencies?.[name] || pkg?.devDependencies?.[name])
}

function detectTargetApp(workspace, port) {
  if (targetUrlArg) return { url: targetUrlArg, command: null, args: [], env: {} }
  if (!shouldStartTarget) return { url: '', command: null, args: [], env: {} }

  const pkg = packageJsonAt(workspace)
  if (!pkg?.scripts?.dev && !pkg?.scripts?.start) return { url: '', command: null, args: [], env: {} }

  // Prevent recursive loop if starting within agentdesk itself
  if (pkg.name === 'agentdesk') {
    return { url: '', command: null, args: [], env: {} }
  }

  if (targetCmdArg) {
    return { url: `http://localhost:${port}`, command: targetCmdArg, args: [], env: { PORT: String(port) }, shellCommand: true }
  }

  if (pkg.scripts.dev && (hasDependency(pkg, 'vite') || pkg.scripts.dev.includes('vite'))) {
    return {
      url: `http://localhost:${port}`,
      command: 'npm',
      args: ['run', 'dev', '--', '--host', '127.0.0.1', '--port', String(port), '--strictPort'],
      env: {},
    }
  }

  if (pkg.scripts.dev && (hasDependency(pkg, 'next') || pkg.scripts.dev.includes('next'))) {
    return {
      url: `http://localhost:${port}`,
      command: 'npm',
      args: ['run', 'dev', '--', '-H', '127.0.0.1', '-p', String(port)],
      env: {},
    }
  }

  const script = pkg.scripts.dev ? 'dev' : 'start'
  return {
    url: `http://localhost:${port}`,
    command: 'npm',
    args: ['run', script],
    env: { PORT: String(port), HOST: '127.0.0.1' },
  }
}

function runAsync(command, commandArgs, options = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, commandArgs, {
      cwd: options.cwd ?? appRoot,
      shell: process.platform === 'win32',
      stdio: ['ignore', 'pipe', 'pipe'],
      env: { ...process.env, ...options.env },
    })
    const chunks = []
    if (child.stdout) child.stdout.on('data', (d) => chunks.push(d))
    if (child.stderr) child.stderr.on('data', (d) => chunks.push(d))
    child.on('close', (code) => {
      const output = Buffer.concat(chunks).toString()
      if (code === 0) resolve(output)
      else reject(Object.assign(new Error(`Exit ${code}`), { output }))
    })
    child.on('error', reject)
  })
}

async function ensureFrontendDeps() {
  const frontendDir = join(appRoot, 'packages', 'frontend')
  const key = hashFiles([join(frontendDir, 'package.json'), join(frontendDir, 'package-lock.json')])
  if (existsSync(join(frontendDir, 'node_modules')) && cacheIsValid('frontend-npm', key)) return
  const t = timer()
  try {
    await runAsync('npm', ['install'], { cwd: frontendDir })
  } catch (err) {
    process.stderr.write((err.output ?? '') + '\n')
    throw new Error('Frontend npm install failed.')
  }
  log(`  ${GREEN('✔')}  Frontend dependencies       ${DIM(`${t()}ms`)}`)
  writeCache('frontend-npm', key)
}

async function ensureFrontendBuilt() {
  const frontendDir = join(appRoot, 'packages', 'frontend')
  const distDir = join(frontendDir, 'dist')
  const key = hashFiles([join(frontendDir, 'package.json'), join(frontendDir, 'package-lock.json')])
  if (existsSync(distDir) && cacheIsValid('frontend-build', key)) return
  const t = timer()
  try {
    await runAsync('npm', ['run', 'build'], { cwd: frontendDir })
  } catch (err) {
    process.stderr.write((err.output ?? '') + '\n')
    throw new Error('Frontend build failed.')
  }
  log(`  ${GREEN('✔')}  Frontend build              ${DIM(`${t()}ms`)}`)
  writeCache('frontend-build', key)
}

async function ensureBackendDeps(python) {
  const requirements = join(appRoot, 'packages', 'backend', 'requirements.txt')
  const r = run(python, ['--version'])
  const pythonVersion = (r.stdout || r.stderr || '').trim()
  const key = `${pythonVersion}:${hashFiles([requirements])}`
  if (cacheIsValid('backend-pip', key)) return
  const t = timer()
  try {
    await runAsync(python, ['-m', 'pip', 'install', '-r', requirements])
  } catch (err) {
    process.stderr.write((err.output ?? '') + '\n')
    throw new Error('Backend pip install failed.')
  }
  log(`  ${GREEN('✔')}  Backend dependencies        ${DIM(`${t()}ms`)}`)
  writeCache('backend-pip', key)
}

async function ensurePlaywright(python) {
  const r = run(python, ['--version'])
  const pythonVersion = (r.stdout || r.stderr || '').trim()
  const key = `${pythonVersion}:chromium`
  if (cacheIsValid('playwright-chromium', key)) return
  const t = timer()
  try {
    await runAsync(python, ['-m', 'playwright', 'install', 'chromium'])
  } catch (err) {
    process.stderr.write((err.output ?? '') + '\n')
    throw new Error('Playwright Chromium install failed.')
  }
  log(`  ${GREEN('✔')}  Playwright Chromium         ${DIM(`${t()}ms`)}`)
  writeCache('playwright-chromium', key)
}

function copyWorkspace(source, target) {
  mkdirSync(target, { recursive: true })
  for (const entry of readdirSync(source)) {
    if (ignoredCopyNames.has(entry)) continue
    const from = join(source, entry)
    const to = join(target, entry)
    const stat = statSync(from)
    if (stat.isDirectory()) copyWorkspace(from, to)
    else if (stat.isFile()) {
      mkdirSync(dirname(to), { recursive: true })
      copyFileSync(from, to)
    }
  }
}

function prepareHostSandbox() {
  rmSync(sandboxWorkspace, { recursive: true, force: true })
  mkdirSync(sandboxWorkspace, { recursive: true })
  copyWorkspace(projectDir, sandboxWorkspace)
  log(`Project repo: ${projectDir}`)
  log(`Host sandbox workspace: ${relative(projectDir, sandboxWorkspace)}`)
}

function spawnForeground(command, commandArgs, options = {}) {
  return spawn(command, commandArgs, {
    cwd: options.cwd ?? appRoot,
    shell: process.platform === 'win32',
    stdio: 'inherit',
    env: { ...process.env, ...options.env },
  })
}

async function startHost() {
  const python = findPython()
  if (!python) {
    throw new Error('Python 3.11+ was not found. Host mode needs Python for FastAPI backend.')
  }

  const workspaceDir = shouldCopySandbox ? sandboxWorkspace : projectDir
  if (shouldCopySandbox) {
    prepareHostSandbox()
  } else {
    log(`Project repo: ${projectDir}`)
    log('Host workspace: connected directly to the current repo.')
  }

  const backendPort = await findFreePort(preferredPortArg ? parseInt(preferredPortArg, 10) : 3000)
  const targetPort = await findFreePort(5173)
  const sandboxUrl = `http://localhost:${backendPort}`
  const targetApp = detectTargetApp(workspaceDir, targetPort)
  if (targetApp.url) log(`Target app URL: ${targetApp.url}`)
  else log('Target app URL: not configured. Use --target-url=http://localhost:5173 or --target-cmd="npm run dev".')

  log(BOLD('Setting up AgentDesk...'))
  await Promise.all([
    (async () => {
      await ensureFrontendDeps()
      await ensureFrontendBuilt()
    })(),
    (async () => {
      await ensureBackendDeps(python)
      await ensurePlaywright(python)
    })(),
  ])

  const backend = spawnForeground(
    python,
    ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(backendPort)],
    {
      cwd: join(appRoot, 'packages', 'backend'),
      env: {
        AGENTDESK_PROJECT_DIR: workspaceDir,
        AGENTDESK_FRONTEND_ORIGIN: sandboxUrl,
        AGENTDESK_TARGET_URL: targetApp.url,
        AGENTDESK_ENABLE_HOST_SUBPROCESS: 'true',
        AGENTDESK_BACKEND_PORT: String(backendPort),
        ...(freeModeArg ? { AGENTDESK_FREE_MODE: 'true' } : {}),
        ...(recordModeArg ? { AGENTDESK_RECORD_MODE: 'true' } : {}),
        ...(cassetteModeArg ? { AGENTDESK_CASSETTE_MODE: 'true' } : {}),
      },
    },
  )

  const target =
    targetApp.command && targetApp.shellCommand
      ? spawnForeground(targetApp.command, [], { cwd: workspaceDir, env: targetApp.env })
      : targetApp.command
        ? spawnForeground(targetApp.command, targetApp.args, { cwd: workspaceDir, env: targetApp.env })
        : null

  const session = {
    version: 1,
    mode: 'host',
    status: 'starting',
    projectDir,
    workspaceDir,
    consoleUrl: sandboxUrl,
    backendUrl: `http://localhost:${backendPort}`,
    targetUrl: targetApp.url,
    startedAt: new Date().toISOString(),
    processes: [
      { name: 'backend', pid: backend.pid },
      ...(target?.pid ? [{ name: 'target', pid: target.pid }] : []),
    ].filter((processInfo) => processInfo.pid),
  }
  writeSession(session)

  await waitForHealth(`http://localhost:${backendPort}/health`, 'Backend')
  if (targetApp.command && targetApp.url) await waitForHealth(targetApp.url, 'Target app')
  writeSession({ ...session, status: 'running' })
  log('AgentDesk host sandbox is running.')
  log(`Console URL: ${sandboxUrl}`)
  if (targetApp.url) log(`Target URL: ${targetApp.url}`)
  openBrowser(sandboxUrl)

  const stop = () => {
    backend.kill()
    target?.kill()
    process.exit(0)
  }
  process.on('SIGINT', stop)
  process.on('SIGTERM', stop)
}

async function main() {
  try {
    if (mode === 'docker') {
      throw new Error('Docker mode has been removed. AgentDesk now runs host-first with automatic MCP setup. Run `agentdesk init`, then `agentdesk`.')
    }

    await startHost()
  } catch (error) {
    console.error(error instanceof Error ? error.message : error)
    process.exit(1)
  }
}

await main()
