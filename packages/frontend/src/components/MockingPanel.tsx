import { useEffect, useState } from 'react'
import { agentdeskApi, type MockingScenarioState } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

const SCENARIO_COLORS: Record<string, string> = {
  success: 'text-green-700 bg-green-50 border-green-200',
  error: 'text-red-700 bg-red-50 border-red-200',
  empty: 'text-yellow-700 bg-yellow-50 border-yellow-200',
  timeout: 'text-orange-700 bg-orange-50 border-orange-200',
  custom: 'text-blue-700 bg-blue-50 border-blue-200',
}

export function MockingPanel() {
  const [state, setState] = useState<MockingScenarioState | null>(null)
  const [loading, setLoading] = useState(false)
  const mockingEnabled = useSandboxStore((s) => s.mockingEnabled)
  const setMocking = useSandboxStore((s) => s.setMocking)
  const setMockingScenario = useSandboxStore((s) => s.setMockingScenario)

  async function refresh() {
    try {
      const data = await agentdeskApi.getMockingScenario()
      setState(data)
    } catch { /* ignore */ }
  }

  useEffect(() => { void refresh() }, [])

  async function handleToggle() {
    setLoading(true)
    await setMocking(!mockingEnabled, true)
    await refresh()
    setLoading(false)
  }

  async function handleScenario(scenario: string) {
    setLoading(true)
    await setMockingScenario(scenario)
    await refresh()
    setLoading(false)
  }

  return (
    <div className="flex flex-col gap-3 overflow-auto p-3">
      {/* Enable/disable toggle */}
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-medium uppercase tracking-[0.07em] text-agent-muted">Mocking</span>
        <button
          type="button"
          disabled={loading}
          onClick={() => void handleToggle()}
          className={`rounded border px-2 py-0.5 text-[10px] font-medium transition ${
            mockingEnabled
              ? 'border-green-300 bg-green-50 text-green-700'
              : 'border-agent-border bg-agent-soft text-agent-muted'
          }`}
        >
          {mockingEnabled ? 'ON' : 'OFF'}
        </button>
      </div>

      {/* Scenario picker */}
      {state && (
        <div className="flex flex-col gap-1.5">
          <span className="text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">Scenario</span>
          <div className="flex flex-col gap-1">
            {Object.entries(state.available_scenarios).map(([key, desc]) => (
              <button
                key={key}
                type="button"
                disabled={loading}
                onClick={() => void handleScenario(key)}
                className={`flex items-start gap-2 rounded border px-2 py-1.5 text-left transition hover:opacity-80 ${
                  state.scenario === key
                    ? (SCENARIO_COLORS[key] ?? 'border-agent-border bg-agent-soft text-agent-ink')
                    : 'border-agent-border bg-white text-agent-muted'
                }`}
              >
                <span className="mt-px text-[9px] font-semibold uppercase">{key}</span>
                <span className="text-[9px] leading-3.5 opacity-70">{desc}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Call counts */}
      {state && Object.keys(state.call_counts).length > 0 && (
        <div className="flex flex-col gap-1">
          <span className="text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">Intercepted calls</span>
          {Object.entries(state.call_counts).map(([service, count]) => (
            <div key={service} className="flex justify-between rounded bg-agent-soft px-2 py-1">
              <span className="text-[10px] text-agent-muted">{service}</span>
              <span className="text-[10px] font-medium tabular-nums text-agent-ink">{count}</span>
            </div>
          ))}
        </div>
      )}

      {/* Domains */}
      {state && (
        <div className="flex flex-col gap-1">
          <span className="text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">Mocked domains</span>
          {Object.keys(state.domains).map((domain) => (
            <div key={domain} className="rounded bg-agent-soft px-2 py-0.5 font-mono text-[9px] text-agent-muted">
              {domain}
            </div>
          ))}
        </div>
      )}

      <button
        type="button"
        onClick={() => void refresh()}
        className="rounded border border-agent-border px-2 py-0.5 text-[9px] text-agent-muted hover:text-agent-ink"
      >
        Refresh
      </button>
    </div>
  )
}
