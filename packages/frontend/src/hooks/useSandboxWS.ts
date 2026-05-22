import { useEffect, useMemo, useRef, useState } from 'react'
import { agentdeskApi, WS_BASE_URL } from '../lib/api'
import {
  useSandboxStore,
  type BrowserPreviewState,
  type FileNode,
  type GuardrailEvent,
  type SandboxResources,
  type Snapshot,
} from '../store/sandbox'

// Discriminated unions with unique shapes per type to allow proper TS narrowing.
import type { CostStats } from '../lib/api'

type SandboxEvent =
  | { type: 'STATUS'; status: 'idle' | 'running' | 'waiting_approval' | 'error' }
  | { type: 'FILE_TREE'; files: FileNode[] }
  | { type: 'FILE_TREE_UPDATED'; tree: FileNode[] }
  | { type: 'FILE_CHANGED'; path: string; content: string; op?: string }
  | { type: 'SNAPSHOT'; snapshot: Snapshot }
  | { type: 'SNAPSHOT_CREATED'; hash: string; label: string; ts: number; command?: string }
  | { type: 'GUARDRAIL_BLOCKED'; event: GuardrailEvent; request_id?: string }
  | { type: 'GUARDRAIL_BLOCKED_RAW'; command: string; reason: string; policy: string; request_id?: string }
  | { type: 'MOCKING'; enabled: boolean }
  | { type: 'RESOURCES'; resources: SandboxResources }
  | { type: 'RESOURCE_UPDATE'; cpu: number; ram_mb: number; credits_remaining?: number }
  | { type: 'SCREENSHOT'; preview: Partial<BrowserPreviewState> }
  | { type: 'SCREENSHOT_RAW'; data: string; url: string; timestamp: number }
  | { type: 'COST_UPDATE'; stats: CostStats }
  | { type: 'ERROR'; message: string }

// Normalise the raw event from the wire into the discriminated union above.
function normaliseEvent(raw: Record<string, unknown>): SandboxEvent {
  const t = raw.type as string
  if (t === 'GUARDRAIL_BLOCKED' && !('event' in raw)) {
    return { ...raw, type: 'GUARDRAIL_BLOCKED_RAW' } as SandboxEvent
  }
  if (t === 'SCREENSHOT' && !('preview' in raw)) {
    return { ...raw, type: 'SCREENSHOT_RAW' } as SandboxEvent
  }
  return raw as SandboxEvent
}

const BASE_RETRY_MS = 1_000
const MAX_RETRY_MS = 30_000

interface UseSandboxWSOptions {
  enabled?: boolean
  url?: string
}

export function useSandboxWS({ enabled = false, url = `${WS_BASE_URL}/ws` }: UseSandboxWSOptions = {}) {
  const [socketState, setSocketState] = useState<'connecting' | 'connected' | 'disconnected'>('connecting')
  const retryCount = useRef(0)
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const destroyed = useRef(false)

  useEffect(() => {
    if (!enabled) return

    destroyed.current = false

    function connect() {
      if (destroyed.current) return
      setSocketState('connecting')
      const socket = new WebSocket(url)

      socket.addEventListener('open', () => {
        retryCount.current = 0
        setSocketState('connected')
        void agentdeskApi.getSandbox().then((sandbox) => {
          useSandboxStore.getState().setSession(sandbox.id, sandbox.project_dir.split(/[\\/]/).at(-1) ?? 'workspace')
          useSandboxStore.getState().setStatus(sandbox.status)
          if (sandbox.target_url) useSandboxStore.getState().updatePreview({ url: sandbox.target_url })
          void useSandboxStore.getState().setMocking(sandbox.mocking_enabled)
        })
        void agentdeskApi.getFileTree().then((tree) => useSandboxStore.getState().setFiles(tree.files))
      })

      socket.addEventListener('close', () => {
        setSocketState('disconnected')
        if (!destroyed.current) scheduleRetry()
      })

      socket.addEventListener('error', () => {
        setSocketState('disconnected')
      })

      socket.addEventListener('message', (message) => {
        const raw = JSON.parse(message.data) as Record<string, unknown>
        const event = normaliseEvent(raw)
        const actions = useSandboxStore.getState()

        switch (event.type) {
          case 'STATUS':
            actions.setStatus(event.status)
            break
          case 'FILE_TREE':
            actions.setFiles(event.files)
            break
          case 'FILE_TREE_UPDATED':
            actions.setFiles(event.tree)
            break
          case 'FILE_CHANGED':
            actions.setFileContent(event.path, event.content, false)
            break
          case 'SNAPSHOT':
            actions.addSnapshot(event.snapshot)
            break
          case 'SNAPSHOT_CREATED':
            actions.addSnapshot({
              id: event.hash,
              hash: event.hash,
              label: event.label,
              timestamp: new Date(event.ts * 1000).toLocaleTimeString(),
              state: 'done',
            })
            break
          case 'GUARDRAIL_BLOCKED':
            actions.setGuardrailPending(event.event)
            break
          case 'GUARDRAIL_BLOCKED_RAW':
            actions.setGuardrailPending({
              id: event.request_id ?? `guardrail_${Date.now()}`,
              command: event.command,
              reason: event.reason,
            })
            break
          case 'MOCKING':
            void actions.setMocking(event.enabled)
            break
          case 'RESOURCES':
            actions.updateResources(event.resources)
            break
          case 'RESOURCE_UPDATE':
            actions.updateResources({
              cpu: event.cpu,
              ramMb: event.ram_mb,
              credits: event.credits_remaining,
            })
            break
          case 'SCREENSHOT':
            actions.updatePreview({ status: 'live', updatedAt: new Date().toISOString(), ...event.preview })
            break
          case 'SCREENSHOT_RAW':
            actions.updatePreview({
              url: event.url,
              screenshot: event.data,
              status: 'live',
              updatedAt: new Date(event.timestamp * 1000).toISOString(),
            })
            break
          case 'COST_UPDATE':
            actions.updateCosts(event.stats)
            break
        }
      })

      return socket
    }

    function scheduleRetry() {
      const delay = Math.min(BASE_RETRY_MS * 2 ** retryCount.current, MAX_RETRY_MS)
      retryCount.current++
      retryTimer.current = setTimeout(connect, delay)
    }

    const socket = connect()

    return () => {
      destroyed.current = true
      if (retryTimer.current !== null) {
        clearTimeout(retryTimer.current)
        retryTimer.current = null
      }
      socket?.close()
    }
  }, [enabled, url])

  const connectionState = enabled ? socketState : 'disabled'

  return useMemo(() => ({ connectionState, url }), [connectionState, url])
}
