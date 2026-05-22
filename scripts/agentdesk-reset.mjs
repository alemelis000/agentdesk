#!/usr/bin/env node
/**
 * agentdesk reset — clear local session data.
 *
 * Usage:
 *   agentdesk reset [--cassettes] [--memory] [--screenshots] [--all] [--yes]
 *
 * With no scope flags, removes: cassettes, memory.json, audit.jsonl, screenshots.
 * --all also removes baselines/ and flows/.
 * --yes skips the confirmation prompt.
 */
import { createInterface } from 'node:readline/promises'
import { existsSync, rmSync, unlinkSync } from 'node:fs'
import { join, resolve } from 'node:path'

const rawArgs = process.argv.slice(2)
const projectArg = rawArgs.find((a) => a.startsWith('--project='))?.split('=')[1]
const projectDir = resolve(projectArg ?? process.env.AGENTDESK_PROJECT_DIR ?? process.env.INIT_CWD ?? process.cwd())
const agentdeskDir = join(projectDir, '.agentdesk')

const flagCassettes   = rawArgs.includes('--cassettes')
const flagMemory      = rawArgs.includes('--memory')
const flagScreenshots = rawArgs.includes('--screenshots')
const flagAll         = rawArgs.includes('--all')
const flagYes         = rawArgs.includes('--yes')

const BOLD  = (s) => `\x1b[1m${s}\x1b[0m`
const DIM   = (s) => `\x1b[2m${s}\x1b[0m`
const GREEN = (s) => `\x1b[32m${s}\x1b[0m`
const RED   = (s) => `\x1b[31m${s}\x1b[0m`

function log(msg) {
  process.stdout.write(`${msg}\n`)
}

// Determine what to delete
// If no scope flags provided, default to cassettes + memory + audit + screenshots (NOT baselines/flows)
const noScopeFlags = !flagCassettes && !flagMemory && !flagScreenshots && !flagAll

const items = []

if (flagCassettes || noScopeFlags || flagAll) {
  items.push({ label: 'cassettes',     path: join(agentdeskDir, 'cassettes'),     type: 'dir' })
}
if (flagMemory || noScopeFlags || flagAll) {
  items.push({ label: 'memory.json',   path: join(agentdeskDir, 'memory.json'),   type: 'file' })
  items.push({ label: 'audit.jsonl',   path: join(agentdeskDir, 'audit.jsonl'),   type: 'file' })
}
if (flagScreenshots || noScopeFlags || flagAll) {
  items.push({ label: 'screenshots',   path: join(agentdeskDir, 'screenshots'),   type: 'dir' })
}
if (flagAll) {
  items.push({ label: 'baselines',     path: join(agentdeskDir, 'baselines'),     type: 'dir' })
  items.push({ label: 'flows',         path: join(agentdeskDir, 'flows'),         type: 'dir' })
}

async function main() {
  log('')
  log(BOLD('agentdesk reset'))
  log(`  Project: ${projectDir}`)
  log('')

  const existing = items.filter((item) => existsSync(item.path))

  if (existing.length === 0) {
    log(DIM('Nothing to delete — all items already absent.'))
    log('')
    process.exit(0)
  }

  log('The following will be deleted:')
  for (const item of existing) {
    log(`  ${RED('✕')}  ${item.label}  ${DIM(item.path)}`)
  }
  log('')

  if (!flagYes && process.stdin.isTTY) {
    const rl = createInterface({ input: process.stdin, output: process.stdout })
    let answer
    try {
      answer = await rl.question('Delete these? (y/N) ')
    } finally {
      rl.close()
    }
    if (answer.trim().toLowerCase() !== 'y') {
      log('Aborted.')
      process.exit(0)
    }
  }

  log('')
  for (const item of existing) {
    try {
      if (item.type === 'dir') {
        rmSync(item.path, { recursive: true, force: true })
      } else {
        unlinkSync(item.path)
      }
      log(`  ${GREEN('✔')}  ${item.label}  ${DIM('deleted')}`)
    } catch (err) {
      log(`  ${RED('✕')}  ${item.label}  ${RED('failed')} — ${err.message}`)
    }
  }
  log('')
  log('Reset complete.')
  log('')
}

await main()
