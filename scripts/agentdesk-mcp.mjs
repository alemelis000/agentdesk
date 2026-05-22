#!/usr/bin/env node

import { spawn, spawnSync } from 'node:child_process'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))
const projectArg = process.argv.find((arg) => arg.startsWith('--project='))
const targetUrlArg = process.argv.find((arg) => arg.startsWith('--target-url='))?.split('=')[1]
const projectDir = resolve(projectArg?.split('=')[1] ?? process.env.AGENTDESK_PROJECT_DIR ?? process.env.INIT_CWD ?? process.cwd())

// Sandbox flags
const isolated = process.argv.includes('--isolated')
const maxToolCallsArg = process.argv.find((arg) => arg.startsWith('--max-tool-calls='))?.split('=')[1]
const maxDurationArg = process.argv.find((arg) => arg.startsWith('--max-duration='))?.split('=')[1]

function parsePythonVersion(str) {
  const m = (str || '').match(/(\d+)\.(\d+)/)
  return m ? [parseInt(m[1], 10), parseInt(m[2], 10)] : [0, 0]
}

function findPython() {
  const candidates = process.platform === 'win32' ? ['py', 'python', 'python3'] : ['python3', 'python']
  for (const candidate of candidates) {
    const r = spawnSync(candidate, ['--version'], { encoding: 'utf-8', shell: process.platform === 'win32' })
    if (r.status !== 0) continue
    const verStr = (r.stdout || r.stderr || '').trim()
    const [maj, min] = parsePythonVersion(verStr)
    if (maj === 3 && min >= 11) return candidate
  }
  return null
}

const python = findPython()
if (!python) {
  console.error('Python 3.11+ was not found. Install Python before starting AgentDesk MCP.')
  process.exit(1)
}

const child = spawn(python, ['-m', 'app.mcp_stdio'], {
  cwd: join(appRoot, 'packages', 'backend'),
  shell: process.platform === 'win32',
  stdio: 'inherit',
  env: {
    ...process.env,
    AGENTDESK_PROJECT_DIR: projectDir,
    AGENTDESK_ENABLE_HOST_SUBPROCESS: process.env.AGENTDESK_ENABLE_HOST_SUBPROCESS ?? 'true',
    ...(targetUrlArg ? { AGENTDESK_TARGET_URL: targetUrlArg } : {}),
    ...(isolated ? { AGENTDESK_ISOLATED: 'true' } : {}),
    ...(maxToolCallsArg ? { AGENTDESK_MAX_TOOL_CALLS: maxToolCallsArg } : {}),
    ...(maxDurationArg ? { AGENTDESK_MAX_DURATION: maxDurationArg } : {}),
  },
})

child.once('exit', (code) => process.exit(code ?? 0))
