#!/usr/bin/env node
/**
 * agentdesk install — install all Python and Node dependencies + Playwright browser.
 * Useful to run once before first use, or after an update.
 */
import { spawn, spawnSync } from 'node:child_process'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))

const BOLD  = (s) => `\x1b[1m${s}\x1b[0m`
const DIM   = (s) => `\x1b[2m${s}\x1b[0m`
const GREEN = (s) => `\x1b[32m${s}\x1b[0m`
const RED   = (s) => `\x1b[31m${s}\x1b[0m`

function log(msg) {
  process.stdout.write(`${msg}\n`)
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
    const r = spawnSync(candidate, ['--version'], {
      encoding: 'utf-8',
      shell: process.platform === 'win32',
      stdio: 'pipe',
    })
    if (r.status !== 0) continue
    const verStr = (r.stdout || r.stderr || '').trim()
    const [maj, min] = parsePythonVersion(verStr)
    if (maj === 3 && min >= 11) return candidate
    log(`  ${RED('!')}  ${candidate} found (${verStr}) but Python 3.11+ is required.`)
  }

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
  return null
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

const SPINNER_FRAMES = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']

async function runStep(label, fn) {
  const startMs = Date.now()
  let frame = 0
  let interval = null

  if (process.stdout.isTTY) {
    interval = setInterval(() => {
      process.stdout.write(`\r  ${SPINNER_FRAMES[frame % SPINNER_FRAMES.length]}  ${label}…`)
      frame += 1
    }, 80)
  } else {
    process.stdout.write(`  Installing ${label}…\n`)
  }

  try {
    await fn()
    if (interval) clearInterval(interval)
    const elapsed = ((Date.now() - startMs) / 1000).toFixed(1)
    process.stdout.write(`\r  ${GREEN('✔')}  ${label}  ${DIM(`${elapsed}s`)}\n`)
  } catch (err) {
    if (interval) clearInterval(interval)
    const elapsed = ((Date.now() - startMs) / 1000).toFixed(1)
    process.stdout.write(`\r  ${RED('✕')}  ${label}  ${DIM(`${elapsed}s`)}\n`)
    throw err
  }
}

async function main() {
  log('')
  log(BOLD('agentdesk install'))
  log('')

  const python = findPython()
  if (!python) {
    process.exit(1)
  }

  const backendDir = join(appRoot, 'packages', 'backend')
  const frontendDir = join(appRoot, 'packages', 'frontend')
  const requirementsFile = join(backendDir, 'requirements.txt')

  let failed = null

  try {
    await runStep('Python backend dependencies', async () => {
      const result = await runAsync(python, ['-m', 'pip', 'install', '-r', requirementsFile])
      return result
    })
  } catch (err) {
    log(RED(`  Backend pip install failed: ${err.message}`))
    if (err.output) process.stderr.write(err.output + '\n')
    failed = 'Backend Python dependencies'
  }

  if (!failed) {
    try {
      await runStep('Frontend Node dependencies', async () => {
        return runAsync('npm', ['install'], { cwd: frontendDir })
      })
    } catch (err) {
      log(RED(`  Frontend npm install failed: ${err.message}`))
      if (err.output) process.stderr.write(err.output + '\n')
      failed = 'Frontend Node dependencies'
    }
  }

  if (!failed) {
    try {
      await runStep('Playwright Chromium browser', async () => {
        return runAsync(python, ['-m', 'playwright', 'install', 'chromium'])
      })
    } catch (err) {
      log(RED(`  Playwright install failed: ${err.message}`))
      if (err.output) process.stderr.write(err.output + '\n')
      failed = 'Playwright Chromium'
    }
  }

  log('')
  if (failed) {
    log(RED(`Installation failed at step: ${failed}`))
    log('Fix the error above and re-run: agentdesk install')
    log('')
    process.exit(1)
  } else {
    log(GREEN('All dependencies installed successfully.'))
    log(`Run ${DIM('agentdesk doctor')} to verify all prerequisites.`)
    log('')
  }
}

await main()
