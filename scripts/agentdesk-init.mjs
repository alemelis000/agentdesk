#!/usr/bin/env node

import { execSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { createInterface } from 'node:readline/promises'
import { fileURLToPath } from 'node:url'

const appRoot = dirname(dirname(fileURLToPath(import.meta.url)))
const rawArgs = process.argv.slice(2)

// ── Help ──────────────────────────────────────────────────────────────────────
if (rawArgs.includes('--help') || rawArgs.includes('-h')) {
  process.stdout.write(`agentdesk init — configure IDE MCP settings for the current project

USAGE
  agentdesk init [options]

OPTIONS
  --target-url=URL    URL of the app AgentDesk will control
  --ide=NAME          cursor | vscode | claudecode | all  (default: all)
  --project=PATH      Project directory (default: cwd)
  --clone=REPO        git clone owner/repo first, then init
  --no-claude-md      Skip injecting the AgentDesk section into CLAUDE.md
  --no-toml           Skip creating agentdesk.toml
  --yes               Non-interactive: skip prompts, use defaults
`)
  process.exit(0)
}

async function promptInit() {
  const rl = createInterface({ input: process.stdin, output: process.stdout })
  try {
    const targetUrlRaw = await rl.question('Target URL of your app? [http://localhost:5173] ')
    const targetUrl = targetUrlRaw.trim() || 'http://localhost:5173'

    const ideRaw = await rl.question('IDE to configure? (cursor/vscode/claudecode/all) [all] ')
    const ide = ideRaw.trim() || 'all'

    const freeModeRaw = await rl.question('Enable FREE_MODE (mocking + cassette replay)? (y/n) [n] ')
    const freeMode = freeModeRaw.trim().toLowerCase() === 'y'

    return { targetUrl, ide, freeMode }
  } finally {
    rl.close()
  }
}

async function main() {
  const projectArg = process.argv.find((arg) => arg.startsWith('--project='))
  const cloneArg = process.argv.find((arg) => arg.startsWith('--clone='))?.split('=').slice(1).join('=')
  let targetUrlArg = process.argv.find((arg) => arg.startsWith('--target-url='))?.split('=')[1]
  let ideArg = process.argv.find((arg) => arg.startsWith('--ide='))?.split('=')[1]?.toLowerCase() || null

  // Interactive wizard when no --target-url and stdin is a TTY and no --yes
  if (!targetUrlArg && process.stdin.isTTY && !process.argv.includes('--yes')) {
    const answers = await promptInit()
    targetUrlArg = answers.targetUrl
    if (!ideArg) ideArg = answers.ide
    if (answers.freeMode) process.env.AGENTDESK_FREE_MODE = 'true'
  }

  if (!ideArg) ideArg = 'all'

  // --clone=owner/repo clones the repo first, then uses it as the project dir
  let rawProjectDir = projectArg?.split('=')[1] ?? process.env.INIT_CWD ?? process.cwd()
  if (cloneArg) {
    const repoName = cloneArg.split('/').pop() ?? cloneArg.replace(/[^a-zA-Z0-9-_]/g, '-')
    const dest = resolve(rawProjectDir, repoName)
    if (!existsSync(dest)) {
      process.stdout.write(`Cloning ${cloneArg} into ${dest}...\n`)
      const url = cloneArg.includes('://') || cloneArg.includes('@')
        ? cloneArg
        : `https://github.com/${cloneArg}.git`
      execSync(`git clone ${url} ${dest}`, { stdio: 'inherit' })
    } else {
      process.stdout.write(`Directory ${dest} already exists, skipping clone.\n`)
    }
    rawProjectDir = dest
  }

  const projectDir = resolve(rawProjectDir)

  function readJson(path) {
    if (!existsSync(path)) return {}
    try {
      return JSON.parse(readFileSync(path, 'utf-8'))
    } catch {
      throw new Error(`${path} exists but is not valid JSON.`)
    }
  }

  const mcpServerConfig = {
    command: 'node',
    args: [
      join(appRoot, 'scripts', 'agentdesk-mcp.mjs'),
      `--project=${projectDir}`,
      ...(targetUrlArg ? [`--target-url=${targetUrlArg}`] : []),
    ],
    env: {
      AGENTDESK_PROJECT_DIR: projectDir,
      AGENTDESK_ENABLE_HOST_SUBPROCESS: 'true',
      ...(targetUrlArg ? { AGENTDESK_TARGET_URL: targetUrlArg } : {}),
      ...(process.env.AGENTDESK_FREE_MODE === 'true' ? { AGENTDESK_FREE_MODE: 'true' } : {}),
    },
  }

  logHeader()

  if (ideArg === 'cursor' || ideArg === 'all') {
    setupCursor()
  }

  if (ideArg === 'vscode' || ideArg === 'all') {
    setupVSCode()
  }

  if (ideArg === 'claudecode' || ideArg === 'all') {
    setupClaudeCode()
  }

  // Always inject AgentDesk context into the project's CLAUDE.md
  if (!process.argv.includes('--no-claude-md')) {
    injectClaudeMd()
  }

  // Always create agentdesk.toml if missing
  if (!process.argv.includes('--no-toml')) {
    ensureAgentdeskToml()
  }

  // Always write .agentdesk/.gitignore so baselines and flows are tracked
  ensureAgentdeskGitignore()

  function logHeader() {
    process.stdout.write(`=== AgentDesk MCP Setup ===\n`)
    process.stdout.write(`Workspace: ${projectDir}\n`)
    if (targetUrlArg) process.stdout.write(`Target URL: ${targetUrlArg}\n`)
    process.stdout.write(`---------------------------\n\n`)
  }

  const CURSOR_AGENTDESK_RULES = `# AgentDesk MCP

AgentDesk is connected as an MCP server. Use its tools on every non-trivial code change.

## After editing UI code

1. \`execute_command\` — build or restart the dev server
2. \`view_browser_state { action: "screenshot" }\` — visually confirm the result
3. If broken → \`manage_snapshots { action: "rollback", snapshot_id: "<hash>" }\`

Never report a UI task done without a screenshot.

## After editing API/backend code

1. \`execute_command\` — run the test suite
2. \`view_browser_state\` — confirm end-to-end if there is a UI

## File operations

- \`read_write_file { action: "read" }\` before every edit
- \`read_write_file { action: "list" }\` to explore directory structures
- \`search_workspace\` to find symbols or strings across files

## Playwright quick reference

| action | when |
|---|---|
| \`screenshot\` | after any change |
| \`navigate\` | open a route |
| \`click\` | trigger a button/link |
| \`type\` | fill a form field (click first) |
| \`wait\` | wait for async state |

## Guardrails

\`.env\`, SSH keys, and certs are write-protected. If blocked, adjust the command.
`

  function setupCursor() {
    const cursorDir = join(projectDir, '.cursor')
    const mcpPath = join(cursorDir, 'mcp.json')
    mkdirSync(cursorDir, { recursive: true })

    const config = readJson(mcpPath)
    config.mcpServers ??= {}
    config.mcpServers.agentdesk = mcpServerConfig

    writeFileSync(mcpPath, `${JSON.stringify(config, null, 2)}\n`)

    // Cursor v0.43+ uses .cursor/rules/*.md — write both for compatibility
    const rulesDir = join(cursorDir, 'rules')
    mkdirSync(rulesDir, { recursive: true })
    writeFileSync(join(rulesDir, 'agentdesk.md'), CURSOR_AGENTDESK_RULES)

    process.stdout.write(`[Cursor] Configured successfully!\n`)
    process.stdout.write(`  MCP config: ${mcpPath}\n`)
    process.stdout.write(`  Rules file: ${join(rulesDir, 'agentdesk.md')}\n\n`)
  }

  function setupVSCode() {
    const vscodeDir = join(projectDir, '.vscode')
    const clineMcpPath = join(vscodeDir, 'cline_mcp_settings.json')
    mkdirSync(vscodeDir, { recursive: true })

    const config = readJson(clineMcpPath)
    config.mcpServers ??= {}
    config.mcpServers.agentdesk = mcpServerConfig

    writeFileSync(clineMcpPath, `${JSON.stringify(config, null, 2)}\n`)
    process.stdout.write(`[VS Code - Cline/Roo Cline] Configured successfully!\n`)
    process.stdout.write(`  Config file: ${clineMcpPath}\n\n`)
  }

  function setupClaudeCode() {
    const mcpScriptPath = join(appRoot, 'scripts', 'agentdesk-mcp.mjs')
    const commandArgs = [
      mcpScriptPath,
      `--project=${projectDir}`,
      ...(targetUrlArg ? [`--target-url=${targetUrlArg}`] : []),
    ]

    process.stdout.write(`[Claude Code] Configuration Instruction:\n`)
    process.stdout.write(`  To connect Claude Code to this local AgentDesk MCP server, run:\n\n`)

    const formattedArgs = commandArgs.map(arg => `"${arg}"`).join(' ')
    const addCommand = `claude mcp add agentdesk node ${formattedArgs}`

    process.stdout.write(`  \x1b[36m${addCommand}\x1b[0m\n\n`)
    process.stdout.write(`  This registers AgentDesk globally in your Claude Code configuration.\n\n`)
  }

  const AGENTDESK_CLAUDE_SECTION = `
## AgentDesk MCP

AgentDesk is running as your MCP server and gives you tools to interact with the workspace and browser directly.

### Key tools

- **\`execute_command\`** — run shell commands with automatic snapshots
- **\`read_write_file\`** — read/write/list workspace files (always read before editing)
- **\`view_browser_state\`** — take screenshots, click, type in the real running app
- **\`manage_snapshots\`** — list snapshots, roll back to undo broken changes
- **\`search_workspace\`** — full-text search across all files

### Visual testing loop

After every UI or API change:
1. \`execute_command\` — build/test
2. \`view_browser_state { action: "screenshot" }\` — visually confirm the result
3. If broken → \`manage_snapshots { action: "rollback" }\`

Never mark a UI task done without a confirming screenshot.
`

  function injectClaudeMd() {
    const claudeMdPath = join(projectDir, 'CLAUDE.md')
    const marker = '## AgentDesk MCP'

    if (existsSync(claudeMdPath)) {
      const existing = readFileSync(claudeMdPath, 'utf-8')
      if (existing.includes(marker)) {
        process.stdout.write(`[CLAUDE.md] AgentDesk section already present, skipping.\n\n`)
        return
      }
      writeFileSync(claudeMdPath, `${existing.trimEnd()}\n${AGENTDESK_CLAUDE_SECTION}`)
      process.stdout.write(`[CLAUDE.md] AgentDesk section appended to ${claudeMdPath}\n\n`)
    } else {
      writeFileSync(claudeMdPath, `# ${projectDir.split(/[/\\]/).pop()}\n${AGENTDESK_CLAUDE_SECTION}`)
      process.stdout.write(`[CLAUDE.md] Created at ${claudeMdPath}\n\n`)
    }
  }

  const DEFAULT_AGENTDESK_TOML = `[security]
blocked_commands = [
  "rm\\\\s+-rf\\\\s+/",
  "curl\\\\b.*\\\\|\\\\s*sh",
  "wget\\\\b.*\\\\|\\\\s*sh",
]
protected_files = [
  ".env",
  ".env.*",
  "*.pem",
  "*.key",
  "credentials.json",
  ".ssh/*",
]
`

  function ensureAgentdeskToml() {
    const tomlPath = join(projectDir, 'agentdesk.toml')
    if (existsSync(tomlPath)) return
    writeFileSync(tomlPath, DEFAULT_AGENTDESK_TOML)
    process.stdout.write(`[agentdesk.toml] Created default guardrails config at ${tomlPath}\n\n`)
  }

  const AGENTDESK_GITIGNORE_CONTENT = `# AgentDesk — tracking policy
#
# COMMIT (shared team value):
#   baselines/   — visual regression golden screenshots
#   flows/       — recorded browser test sequences
#
# DO NOT COMMIT (local session state):

usage.json
audit.jsonl
session.json
*.pid

# Host sandbox copy (too large, derived from the repo itself)
host-sandbox/

# Build/install cache
cache/
`

  function ensureAgentdeskGitignore() {
    const agentdeskDir = join(projectDir, '.agentdesk')
    const gitignorePath = join(agentdeskDir, '.gitignore')
    mkdirSync(agentdeskDir, { recursive: true })

    // Always overwrite — we own this file and want it current
    writeFileSync(gitignorePath, AGENTDESK_GITIGNORE_CONTENT)
    process.stdout.write(`[.agentdesk/.gitignore] Written — baselines/ and flows/ will be tracked by git.\n\n`)
  }
}

await main()
