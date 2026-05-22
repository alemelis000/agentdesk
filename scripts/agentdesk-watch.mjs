#!/usr/bin/env node
/**
 * agentdesk watch — live terminal dashboard for a running agent session.
 *
 * Run this in a second terminal while `agentdesk agent` is active.
 * Reads session data from .agentdesk/sessions/ and renders a live
 * Rich dashboard (or a simple status line if Rich is not installed).
 *
 * Usage:
 *   agentdesk watch [--project=PATH] [--session=SESSION_ID]
 */

import { spawn, spawnSync } from 'node:child_process'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))

const rawArgs    = process.argv.slice(2)
const projectArg = rawArgs.find((a) => a.startsWith('--project='))?.split('=')[1]
const sessionArg = rawArgs.find((a) => a.startsWith('--session='))?.split('=')[1]
const projectDir = resolve(projectArg ?? process.env.AGENTDESK_PROJECT_DIR ?? process.env.INIT_CWD ?? process.cwd())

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
  process.stderr.write('agentdesk watch: Python 3.11+ not found.\n')
  process.exit(1)
}

const args = ['-m', 'app.tui.dashboard', `--project=${projectDir}`]
if (sessionArg) args.push(`--session=${sessionArg}`)

const child = spawn(python, args, {
  cwd: join(appRoot, 'packages', 'backend'),
  shell: process.platform === 'win32',
  stdio: 'inherit',
  env: {
    ...process.env,
    AGENTDESK_PROJECT_DIR: projectDir,
  },
})

child.once('exit', (code) => process.exit(code ?? 0))
