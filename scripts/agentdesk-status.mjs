#!/usr/bin/env node
/**
 * agentdesk status — show whether the sandbox is running and its URLs.
 * Reads .agentdesk/session.json and pings /health.
 */
import { existsSync, readFileSync } from 'node:fs'
import { join, resolve } from 'node:path'

const rawArgs = process.argv.slice(2)
const projectArg = rawArgs.find((a) => a.startsWith('--project='))?.split('=')[1]
const projectDir = resolve(projectArg ?? process.env.AGENTDESK_PROJECT_DIR ?? process.env.INIT_CWD ?? process.cwd())

const BOLD   = (s) => `\x1b[1m${s}\x1b[0m`
const DIM    = (s) => `\x1b[2m${s}\x1b[0m`
const GREEN  = (s) => `\x1b[32m${s}\x1b[0m`
const RED    = (s) => `\x1b[31m${s}\x1b[0m`
const CYAN   = (s) => `\x1b[36m${s}\x1b[0m`
const YELLOW = (s) => `\x1b[33m${s}\x1b[0m`

function log(msg) {
  process.stdout.write(`${msg}\n`)
}

async function pingUrl(url, timeoutMs = 3000) {
  try {
    const controller = new AbortController()
    const id = setTimeout(() => controller.abort(), timeoutMs)
    const res = await fetch(url, { signal: controller.signal })
    clearTimeout(id)
    return res.ok
  } catch {
    return false
  }
}

function processExists(pid) {
  try {
    process.kill(pid, 0)
    return true
  } catch {
    return false
  }
}

async function main() {
  const sessionFile = join(projectDir, '.agentdesk', 'session.json')

  if (!existsSync(sessionFile)) {
    log(RED('No session found.'))
    log(`Run: ${DIM('agentdesk --target-url=http://localhost:5173')} to start the sandbox.`)
    process.exit(1)
  }

  let session
  try {
    session = JSON.parse(readFileSync(sessionFile, 'utf-8'))
  } catch {
    log(RED('Could not parse .agentdesk/session.json — it may be corrupt.'))
    process.exit(1)
  }

  log('')
  log(BOLD('AgentDesk Session'))
  log(`  ${DIM('Project:')}    ${session.projectDir ?? projectDir}`)
  log(`  ${DIM('Mode:')}       ${session.mode ?? 'host'}`)
  log(`  ${DIM('Started:')}    ${session.startedAt ?? 'unknown'}`)
  log('')

  // Ping backend /health
  const backendUrl = session.backendUrl ?? session.consoleUrl
  if (backendUrl) {
    process.stdout.write(`  Pinging backend… `)
    const backendOk = await pingUrl(`${backendUrl}/health`)
    if (backendOk) {
      log(GREEN('RUNNING'))
    } else {
      log(RED('STOPPED'))
    }
    log(`  ${DIM('Backend URL:')}  ${CYAN(backendUrl)}`)
  }

  // Ping target app
  const targetUrl = session.targetUrl
  if (targetUrl) {
    process.stdout.write(`  Pinging target…  `)
    const targetOk = await pingUrl(targetUrl)
    if (targetOk) {
      log(GREEN('REACHABLE'))
    } else {
      log(YELLOW('UNREACHABLE'))
    }
    log(`  ${DIM('Target URL:')}   ${CYAN(targetUrl)}`)
  }

  // Check PIDs
  const processes = session.processes ?? []
  if (processes.length > 0) {
    log('')
    log(BOLD('Processes'))
    for (const proc of processes) {
      if (!proc.pid) continue
      const alive = processExists(proc.pid)
      const status = alive ? GREEN('alive') : RED('dead')
      log(`  ${DIM(proc.name ?? 'process')}  pid=${proc.pid}  ${status}`)
    }
  }

  log('')
  if (backendUrl) {
    log(`  Console: ${CYAN(backendUrl)}`)
  }
  if (targetUrl) {
    log(`  Target:  ${CYAN(targetUrl)}`)
  }
  log('')
  log(DIM('Run `agentdesk stop` to stop the sandbox.'))
  log('')
}

await main()
