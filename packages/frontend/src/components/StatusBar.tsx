import { IconBox, IconCpu, IconDatabase, IconCurrencyDollar } from '@tabler/icons-react'
import { useSandboxStore } from '../store/sandbox'

export function StatusBar() {
  const resources = useSandboxStore((s) => s.resources)
  const sessionId = useSandboxStore((s) => s.sessionId)
  const costs = useSandboxStore((s) => s.costs)

  return (
    <footer className="flex h-6 shrink-0 items-center justify-between border-t border-agent-border bg-[#f8f8f7] px-4">
      <div className="flex items-center gap-2.5">
        <div className="status-item">
          <IconCpu size={12} />
          CPU <span className="status-pill">{resources.cpu}%</span>
        </div>
        <span className="status-divider" />
        <div className="status-item">
          <IconDatabase size={12} />
          RAM <span className="status-pill">{(resources.ramMb / 1024).toFixed(1)} GB</span>
        </div>
        {costs && costs.total_calls > 0 && (
          <>
            <span className="status-divider" />
            <div className="status-item">
              <IconCurrencyDollar size={12} />
              <span className="status-pill text-green-700">${costs.total_cost_usd.toFixed(4)}</span>
              <span className="text-agent-faint ml-1">{costs.total_calls} calls</span>
            </div>
          </>
        )}
        <span className="status-divider" />
        <div className="status-item">
          <IconBox size={12} />
          {sessionId ?? 'no sandbox'}
        </div>
      </div>
      <div className="flex items-center gap-2.5">
        <div className="status-item">
          MCP <span className={sessionId ? 'ml-1 text-green-500' : 'ml-1 text-agent-faint'}>{sessionId ? 'online' : 'waiting'}</span> Cursor + Claude Code
        </div>
        <span className="status-divider" />
        <div className="status-item">
          <span className="rounded bg-blue-50 px-1.5 py-px text-[9px] font-medium text-blue-700">local mode</span>
        </div>
      </div>
    </footer>
  )
}
