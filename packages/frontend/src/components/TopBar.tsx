import {
  IconShare, IconShield, IconShieldCheck, IconSparkles,
  IconSearch, IconLayoutGrid, IconArrowsSplit2,
} from '@tabler/icons-react'
import { useState } from 'react'
import { useSandboxStore } from '../store/sandbox'
import { RecordingControl } from './RecordingControl'
import { TemplateGallery } from './TemplateGallery'
import { AgentComparison } from './AgentComparison'

interface Props {
  onSearchOpen: () => void
}

export function TopBar({ onSearchOpen }: Props) {
  const projectName = useSandboxStore((s) => s.projectName)
  const sessionId = useSandboxStore((s) => s.sessionId)
  const status = useSandboxStore((s) => s.status)
  const mockingEnabled = useSandboxStore((s) => s.mockingEnabled)
  const setMocking = useSandboxStore((s) => s.setMocking)
  const costs = useSandboxStore((s) => s.costs)

  const [showTemplates, setShowTemplates] = useState(false)
  const [showComparison, setShowComparison] = useState(false)

  return (
    <>
      <header className="flex h-10 shrink-0 items-center justify-between border-b border-agent-border bg-white px-4">
        <div className="flex items-center gap-3">
          <span className="text-[13px] font-medium tracking-[-0.03em] text-agent-ink">agentdesk</span>
          <span className="rounded border border-agent-border bg-agent-soft px-2 py-0.5 text-[11px] text-agent-muted">
            {projectName} / {sessionId}
          </span>
          <span className="size-1.5 rounded-full bg-green-500" />
          <span className="text-[11px] text-agent-muted">{status.replace('_', ' ')}</span>
          {costs && costs.total_calls > 0 && (
            <span className="rounded border border-green-200 bg-green-50 px-1.5 py-0.5 text-[10px] font-medium text-green-700">
              ${costs.total_cost_usd.toFixed(4)} · {costs.total_calls} calls
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <RecordingControl />

          <button
            type="button"
            onClick={onSearchOpen}
            className="agent-button border-agent-border text-agent-muted"
            title="Search in workspace (Ctrl+Shift+F)"
          >
            <IconSearch size={13} />
          </button>

          <button
            type="button"
            onClick={() => setShowTemplates(true)}
            className="agent-button border-agent-border text-agent-muted"
            title="Template Gallery"
          >
            <IconLayoutGrid size={13} />
            templates
          </button>

          <button
            type="button"
            onClick={() => setShowComparison(true)}
            className="agent-button border-agent-border text-agent-muted"
            title="Agent Comparison"
          >
            <IconArrowsSplit2 size={13} />
          </button>

          <button
            type="button"
            className={mockingEnabled ? 'agent-button border-green-300 text-green-700' : 'agent-button border-amber-300 text-amber-600'}
            onClick={() => void setMocking(!mockingEnabled, true)}
          >
            {mockingEnabled ? <IconShieldCheck size={13} /> : <IconShield size={13} />}
            mocking {mockingEnabled ? 'on' : 'off'}
          </button>

          <button type="button" className="agent-button border-agent-border-strong bg-agent-soft text-agent-ink">
            <IconShare size={13} />
            share
          </button>
        </div>
      </header>

      <div className="flex shrink-0 items-center justify-between border-b border-agent-border bg-[#fafaf8] px-4 py-1.5">
        <span className="flex items-center gap-1.5 text-[10px] text-agent-muted">
          <IconSparkles size={12} />
          Running locally. Sandbox uses your CPU/RAM.
        </span>
        <button
          type="button"
          className="rounded border border-violet-200 bg-violet-50 px-2 py-0.5 text-[10px] font-medium text-violet-700"
        >
          Upgrade to Cloud
        </button>
      </div>

      {showTemplates && <TemplateGallery onClose={() => setShowTemplates(false)} />}
      {showComparison && <AgentComparison onClose={() => setShowComparison(false)} />}
    </>
  )
}
