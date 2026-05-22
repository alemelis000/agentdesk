import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, unlinkSync } from 'node:fs'
import { join, resolve } from 'node:path'

const projectArg = process.argv.find((arg) => arg.startsWith('--project='))
const projectDir = resolve(projectArg?.split('=')[1] ?? process.env.INIT_CWD ?? process.cwd())
const sessionFile = join(projectDir, '.agentdesk', 'session.json')

function run(command, args, options = {}) {
  return spawnSync(command, args, { stdio: options.stdio ?? 'inherit', shell: process.platform === 'win32' })
}

function readSession() {
  if (!existsSync(sessionFile)) return null
  try {
    return JSON.parse(readFileSync(sessionFile, 'utf-8'))
  } catch {
    return null
  }
}

function killPid(pid) {
  if (!pid) return
  if (process.platform === 'win32') run('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore' })
  else run('kill', ['-TERM', String(pid)], { stdio: 'ignore' })
}

const session = readSession()
for (const processInfo of session?.processes ?? []) killPid(processInfo.pid)

if (existsSync(sessionFile)) unlinkSync(sessionFile)
