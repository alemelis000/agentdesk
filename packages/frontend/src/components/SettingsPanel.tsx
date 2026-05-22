import {
  IconLink,
  IconServer,
  IconShield,
  IconDatabase,
  IconKey,
  IconCheck,
  IconAlertCircle,
  IconTrash,
  IconClipboard,
} from '@tabler/icons-react'
import { type ReactNode, useState, useEffect } from 'react'
import { agentdeskApi, API_BASE_URL } from '../lib/api'
import type { CassetteStats, MockingScenarioState } from '../lib/api'

interface HealthResponse {
  status: string
  record_mode?: boolean
  cassette_mode?: boolean
  [key: string]: unknown
}

interface AuthStatusResponse {
  configured: boolean
  [key: string]: unknown
}

interface SettingsData {
  health: HealthResponse | null
  cassetteStats: CassetteStats | null
  mockingState: MockingScenarioState | null
  authStatus: AuthStatusResponse | null
}

function SectionHeader({ icon, label }: { icon: ReactNode; label: string }) {
  return (
    <div className="mb-2 flex items-center gap-1.5 text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">
      {icon}
      {label}
    </div>
  )
}

function Badge({ children, variant = 'neutral' }: { children: ReactNode; variant?: 'green' | 'amber' | 'neutral' }) {
  const cls =
    variant === 'green'
      ? 'border-green-200 bg-green-50 text-green-700'
      : variant === 'amber'
        ? 'border-amber-200 bg-amber-50 text-amber-700'
        : 'border-agent-border bg-agent-soft text-agent-muted'
  return (
    <span className={`rounded border px-1.5 py-0.5 text-[9px] font-medium ${cls}`}>{children}</span>
  )
}

function Skeleton() {
  return <span className="inline-block h-3 w-20 animate-pulse rounded bg-agent-border opacity-60" />
}

export function SettingsPanel() {
  const [data, setData] = useState<SettingsData>({
    health: null,
    cassetteStats: null,
    mockingState: null,
    authStatus: null,
  })
  const [loading, setLoading] = useState(true)
  const [targetUrl, setTargetUrl] = useState('')
  const [savingUrl, setSavingUrl] = useState(false)
  const [saveUrlMsg, setSaveUrlMsg] = useState<string | null>(null)
  const [clearConfirm, setClearConfirm] = useState(false)
  const [clearMsg, setClearMsg] = useState<string | null>(null)
  const [freeModeLoading, setFreeModeLoading] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function fetchAll() {
      setLoading(true)
      const results = await Promise.allSettled([
        fetch(`${API_BASE_URL}/health`).then((r) => (r.ok ? r.json() as Promise<HealthResponse> : null)),
        agentdeskApi.getCassetteStats(),
        agentdeskApi.getMockingScenario(),
        fetch(`${API_BASE_URL}/v1/auth/status`).then((r) => (r.ok ? r.json() as Promise<AuthStatusResponse> : null)),
      ])
      if (cancelled) return
      setData({
        health: results[0].status === 'fulfilled' ? results[0].value : null,
        cassetteStats: results[1].status === 'fulfilled' ? results[1].value : null,
        mockingState: results[2].status === 'fulfilled' ? results[2].value : null,
        authStatus: results[3].status === 'fulfilled' ? results[3].value : null,
      })
      setLoading(false)
    }
    void fetchAll()
    return () => { cancelled = true }
  }, [])

  async function handleSaveUrl() {
    setSavingUrl(true)
    setSaveUrlMsg(null)
    try {
      const res = await fetch(`${API_BASE_URL}/v1/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ targetUrl }),
      })
      if (res.ok) {
        setSaveUrlMsg('Saved.')
      } else {
        setSaveUrlMsg(`Not saved (${res.status}). Copy this URL and restart with --target-url.`)
      }
    } catch {
      setSaveUrlMsg('Endpoint not available. Copy this URL and restart with --target-url.')
    }
    setSavingUrl(false)
  }

  async function handleEnableFreeMode() {
    setFreeModeLoading(true)
    try {
      await fetch(`${API_BASE_URL}/v1/mocking/toggle`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: true }),
      })
      await agentdeskApi.setMockingScenario('success')
      const mockingState = await agentdeskApi.getMockingScenario()
      setData((d) => ({ ...d, mockingState }))
    } catch {
      // best-effort
    }
    setFreeModeLoading(false)
  }

  async function handleClearCassettes() {
    if (!clearConfirm) {
      setClearConfirm(true)
      return
    }
    setClearMsg(null)
    try {
      const res = await fetch(`${API_BASE_URL}/v1/cassettes`, { method: 'DELETE' })
      if (res.ok) {
        setClearMsg('All cassettes cleared.')
        const cassetteStats = await agentdeskApi.getCassetteStats()
        setData((d) => ({ ...d, cassetteStats }))
      } else {
        setClearMsg(`Error: ${res.status}`)
      }
    } catch {
      setClearMsg('Failed to clear cassettes.')
    }
    setClearConfirm(false)
  }

  async function handleCopyUrl() {
    try {
      await navigator.clipboard.writeText(targetUrl || window.location.origin)
    } catch {
      // silently ignore
    }
  }

  const freeModeActive = data.mockingState?.enabled && data.mockingState?.scenario === 'success'
  const recordModeActive = data.health?.record_mode === true
  const cassetteModeActive = data.health?.cassette_mode === true

  return (
    <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-3 text-[10px]">

      {/* Connection */}
      <section>
        <SectionHeader icon={<IconLink size={12} />} label="Connection" />
        <div className="flex flex-col gap-2 rounded-md bg-agent-soft p-2.5">
          <div>
            <div className="mb-1 text-[9px] font-medium text-agent-muted">Target URL</div>
            <div className="flex gap-1">
              <input
                type="text"
                value={targetUrl}
                onChange={(e) => setTargetUrl(e.target.value)}
                placeholder={window.location.origin}
                className="min-w-0 flex-1 rounded border border-agent-border bg-white px-2 py-1 text-[10px] text-agent-ink outline-none focus:border-violet-400"
              />
              <button
                type="button"
                onClick={() => void handleSaveUrl()}
                disabled={savingUrl}
                className="rounded border border-agent-border bg-white px-2 py-1 text-[9px] text-agent-muted hover:text-agent-ink disabled:opacity-50"
              >
                Save
              </button>
              <button
                type="button"
                onClick={() => void handleCopyUrl()}
                title="Copy URL"
                className="rounded border border-agent-border bg-white px-1.5 py-1 text-agent-muted hover:text-agent-ink"
              >
                <IconClipboard size={11} />
              </button>
            </div>
            {saveUrlMsg && (
              <p className="mt-1 text-[9px] text-agent-muted">{saveUrlMsg}</p>
            )}
          </div>

          <div>
            <div className="mb-1 text-[9px] font-medium text-agent-muted">Backend</div>
            <span className="font-mono text-agent-ink">
              {loading ? <Skeleton /> : API_BASE_URL}
            </span>
          </div>
        </div>
      </section>

      {/* Mode */}
      <section>
        <SectionHeader icon={<IconServer size={12} />} label="Mode" />
        <div className="flex flex-col gap-2 rounded-md bg-agent-soft p-2.5">
          {/* FREE_MODE toggle */}
          <div className="flex items-center justify-between gap-2">
            <div className="flex-1">
              <div className="font-medium text-agent-ink">FREE_MODE</div>
              <div className="text-[9px] text-agent-muted">Mocking on, cassette replay on (zero API cost)</div>
            </div>
            <button
              type="button"
              onClick={() => void handleEnableFreeMode()}
              disabled={freeModeLoading || freeModeActive === true}
              className={`relative h-4 w-7 shrink-0 rounded-full border transition ${
                freeModeActive
                  ? 'border-green-400 bg-green-500'
                  : 'border-agent-border bg-agent-border/40'
              } disabled:opacity-60`}
              title={freeModeActive ? 'FREE_MODE is active' : 'Enable FREE_MODE'}
            >
              <span
                className={`absolute top-0.5 h-3 w-3 rounded-full bg-white shadow transition-all ${
                  freeModeActive ? 'left-3' : 'left-0.5'
                }`}
              />
            </button>
          </div>

          {/* RECORD_MODE */}
          <div className="flex items-center justify-between gap-2">
            <div className="flex-1">
              <div className="font-medium text-agent-ink">RECORD_MODE</div>
              <div className="text-[9px] text-agent-muted">Run with --record-mode flag to enable</div>
            </div>
            {loading ? (
              <Skeleton />
            ) : recordModeActive ? (
              <Badge variant="green">Active</Badge>
            ) : (
              <Badge variant="neutral">Off</Badge>
            )}
          </div>

          {/* CASSETTE_MODE */}
          <div className="flex items-center justify-between gap-2">
            <div className="flex-1">
              <div className="font-medium text-agent-ink">CASSETTE_MODE</div>
              <div className="text-[9px] text-agent-muted">Run with --cassette-mode flag to enable</div>
            </div>
            {loading ? (
              <Skeleton />
            ) : cassetteModeActive ? (
              <Badge variant="green">Active</Badge>
            ) : (
              <Badge variant="neutral">Off</Badge>
            )}
          </div>
        </div>
      </section>

      {/* Cassettes */}
      <section>
        <SectionHeader icon={<IconDatabase size={12} />} label="Cassettes" />
        <div className="flex flex-col gap-2 rounded-md bg-agent-soft p-2.5">
          {loading ? (
            <div className="flex gap-4">
              <Skeleton />
              <Skeleton />
            </div>
          ) : data.cassetteStats ? (
            <>
              <div className="flex gap-4">
                <div>
                  <div className="text-[9px] text-agent-muted">Total</div>
                  <div className="font-mono font-medium text-agent-ink">{data.cassetteStats.total}</div>
                </div>
                <div>
                  <div className="text-[9px] text-agent-muted">Services</div>
                  <div className="font-mono font-medium text-agent-ink">
                    {Object.keys(data.cassetteStats.by_service).length}
                  </div>
                </div>
                {data.cassetteStats.cassettes_dir && (
                  <div className="min-w-0 flex-1">
                    <div className="text-[9px] text-agent-muted">Directory</div>
                    <div className="truncate font-mono text-[9px] text-agent-muted">{data.cassetteStats.cassettes_dir}</div>
                  </div>
                )}
              </div>
              {Object.keys(data.cassetteStats.by_service).length > 0 && (
                <div className="flex flex-wrap gap-1">
                  {Object.entries(data.cassetteStats.by_service).map(([svc, count]) => (
                    <span key={svc} className="rounded border border-agent-border bg-white px-1.5 py-0.5 text-[9px] text-agent-muted">
                      {svc}: {count}
                    </span>
                  ))}
                </div>
              )}
            </>
          ) : (
            <span className="text-[9px] text-agent-faint">No cassette data available</span>
          )}

          <div className="flex items-center gap-2 pt-1">
            <button
              type="button"
              onClick={() => void handleClearCassettes()}
              className={`rounded border px-2 py-1 text-[9px] font-medium transition ${
                clearConfirm
                  ? 'border-red-400 bg-red-50 text-red-700 hover:bg-red-100'
                  : 'border-agent-border bg-white text-agent-muted hover:border-red-300 hover:text-red-600'
              }`}
            >
              <IconTrash size={10} className="mr-0.5 inline" />
              {clearConfirm ? 'Confirm clear all?' : 'Clear all cassettes'}
            </button>
            {clearConfirm && (
              <button
                type="button"
                onClick={() => setClearConfirm(false)}
                className="text-[9px] text-agent-muted underline"
              >
                Cancel
              </button>
            )}
            {clearMsg && <span className="text-[9px] text-agent-muted">{clearMsg}</span>}
          </div>
        </div>
      </section>

      {/* Auth */}
      <section>
        <SectionHeader icon={<IconKey size={12} />} label="Auth" />
        <div className="flex flex-col gap-1.5 rounded-md bg-agent-soft p-2.5">
          <div className="flex items-center gap-2">
            <span className="text-agent-ink">API key</span>
            {loading ? (
              <Skeleton />
            ) : data.authStatus?.configured ? (
              <Badge variant="green">
                <IconCheck size={9} className="mr-0.5 inline" />
                Configured
              </Badge>
            ) : (
              <Badge variant="amber">
                <IconAlertCircle size={9} className="mr-0.5 inline" />
                Not set
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-1 text-[9px] text-agent-muted">
            <IconShield size={10} className="shrink-0" />
            Set <code className="rounded bg-agent-border/40 px-0.5">AGENTDESK_API_KEY</code> env var to protect HTTP endpoints.
          </div>
        </div>
      </section>
    </div>
  )
}
