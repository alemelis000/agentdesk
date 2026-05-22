#!/usr/bin/env node

import { spawnSync } from 'node:child_process'
import { resolve } from 'node:path'

const backendUrl = process.env.AGENTDESK_BACKEND_URL ?? 'http://localhost:8080'
const targetUrl = process.env.AGENTDESK_TARGET_URL ?? ''
const projectDir = resolve(process.env.AGENTDESK_PROJECT_DIR ?? process.cwd())

function log(message) {
  process.stdout.write(`${message}\n`)
}

async function request(path, init) {
  const response = await fetch(`${backendUrl}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...init?.headers,
    },
  })
  if (!response.ok) throw new Error(`${path} failed with ${response.status}: ${await response.text()}`)
  return response.json()
}

function run(command, args, options = {}) {
  return spawnSync(command, args, {
    cwd: options.cwd ?? process.cwd(),
    encoding: 'utf-8',
    shell: false,
    env: { ...process.env, ...options.env },
  })
}

function findPython() {
  for (const candidate of ['python', 'py', 'python3']) {
    if (run(candidate, ['--version']).status === 0) return candidate
  }
  return null
}

const health = await request('/health')
log(`backend ok: ${health.session_id}`)

const sandbox = await request('/v1/sandbox')
log(`workspace: ${sandbox.project_dir}`)
if (targetUrl || sandbox.target_url) {
  const preview = await request('/v1/browser/action', {
    method: 'POST',
    body: JSON.stringify({ action: 'screenshot', url: targetUrl || sandbox.target_url, full_page: false }),
  })
  if (!preview.screenshot?.startsWith('data:image/png;base64,')) throw new Error('browser screenshot missing')
  log(`browser ok: ${preview.url}`)
}

const python = findPython()
if (python) {
  const mcp = run(
    python,
    [
      '-c',
      "import asyncio, json; from app.mcp_server import call_tool; r=asyncio.run(call_tool('execute_command', {'command':'cd'})); print(r[0].text)",
    ],
    {
      cwd: resolve('packages/backend'),
      env: {
        AGENTDESK_PROJECT_DIR: projectDir,
        AGENTDESK_ENABLE_HOST_SUBPROCESS: 'true',
        AGENTDESK_TARGET_URL: targetUrl || sandbox.target_url || '',
      },
    },
  )
  if (mcp.status !== 0) throw new Error(mcp.stderr || 'MCP execute_command smoke failed')
  const payload = JSON.parse(mcp.stdout)
  if (payload.exit_code !== 0) throw new Error(payload.stderr || 'MCP command returned non-zero')
  log('mcp ok: execute_command')
}

log('agentdesk smoke ok')
