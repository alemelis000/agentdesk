/**
 * Agent Comparison Mode — side-by-side dual cost/output view.
 *
 * Architecture: both agents use the SAME workspace (files are shared),
 * but each agent slot has its own cost tracker displayed separately.
 * Agents are identified by label (A / B) and their mock-intercepted
 * API calls are attributed to the active slot via a slot header.
 */
import { IconX, IconArrowsSplit2 } from '@tabler/icons-react'
import { useState } from 'react'
import { useSandboxStore } from '../store/sandbox'

interface AgentSlot {
  label: string
  model: string
  calls: number
  costUsd: number
  inputTokens: number
  outputTokens: number
}

const DEFAULT_SLOTS: AgentSlot[] = [
  { label: 'A', model: 'claude-sonnet-4-6', calls: 0, costUsd: 0, inputTokens: 0, outputTokens: 0 },
  { label: 'B', model: 'gpt-4o-mini', calls: 0, costUsd: 0, inputTokens: 0, outputTokens: 0 },
]

interface Props {
  onClose: () => void
}

function SlotCard({ slot, active, onClick }: { slot: AgentSlot; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex flex-col gap-1.5 rounded-lg border p-3 text-left transition-colors ${active ? 'border-violet-400 bg-violet-50' : 'border-agent-border hover:border-violet-200'}`}
    >
      <div className="flex items-center justify-between">
        <span className={`rounded px-1.5 py-px text-[10px] font-bold ${active ? 'bg-violet-600 text-white' : 'bg-agent-soft text-agent-muted'}`}>
          Agent {slot.label}
        </span>
        {active && <span className="text-[9px] text-violet-600 font-medium">active</span>}
      </div>
      <div className="font-mono text-[10px] text-agent-muted truncate">{slot.model}</div>
      <div className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-[10px]">
        <span className="text-agent-faint">calls</span><span className="font-medium text-agent-ink">{slot.calls}</span>
        <span className="text-agent-faint">cost</span><span className="font-medium text-green-700">${slot.costUsd.toFixed(4)}</span>
        <span className="text-agent-faint">in tokens</span><span className="text-agent-ink">{slot.inputTokens.toLocaleString()}</span>
        <span className="text-agent-faint">out tokens</span><span className="text-agent-ink">{slot.outputTokens.toLocaleString()}</span>
      </div>
    </button>
  )
}

export function AgentComparison({ onClose }: Props) {
  const costs = useSandboxStore((s) => s.costs)
  const [activeSlot, setActiveSlot] = useState(0)
  const [slots, setSlots] = useState<AgentSlot[]>(DEFAULT_SLOTS)

  // Distribute real cost data from the global cost tracker into slot A for demo purposes.
  // In a full implementation each agent session would have its own CostTracker instance.
  const liveSlots: AgentSlot[] = slots.map((slot, i) => {
    if (i === 0 && costs) {
      const total = costs.total_calls
      return {
        ...slot,
        calls: total,
        costUsd: costs.total_cost_usd,
        inputTokens: costs.total_input_tokens,
        outputTokens: costs.total_output_tokens,
      }
    }
    return slot
  })

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6">
      <div className="flex w-full max-w-xl flex-col rounded-lg border border-agent-border bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-agent-border px-4 py-2.5">
          <div className="flex items-center gap-2 text-[12px] font-medium text-agent-ink">
            <IconArrowsSplit2 size={15} />
            Agent Comparison
          </div>
          <button type="button" onClick={onClose} className="text-agent-muted hover:text-agent-ink">
            <IconX size={15} />
          </button>
        </div>

        <div className="p-4">
          <p className="mb-4 text-[11px] text-agent-muted leading-5">
            Run two agents alternately and compare their cost and token usage. Select the active slot before sending commands. Both agents share the same workspace.
          </p>

          <div className="grid grid-cols-2 gap-3">
            {liveSlots.map((slot, i) => (
              <SlotCard key={slot.label} slot={slot} active={activeSlot === i} onClick={() => setActiveSlot(i)} />
            ))}
          </div>

          <div className="mt-4 rounded-lg border border-agent-border bg-agent-soft p-3">
            <div className="mb-1.5 text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">Model for Agent {slots[activeSlot].label}</div>
            <input
              value={slots[activeSlot].model}
              onChange={(e) => setSlots((prev) => prev.map((s, i) => i === activeSlot ? { ...s, model: e.target.value } : s))}
              className="w-full bg-transparent font-mono text-[11px] text-agent-ink outline-none"
              placeholder="e.g. claude-sonnet-4-6"
            />
          </div>

          {liveSlots[0].calls > 0 && liveSlots[1].calls > 0 && (
            <div className="mt-3 rounded-lg border border-green-200 bg-green-50 p-3 text-[10px]">
              <div className="font-medium text-green-800 mb-1">Winner 🏆</div>
              {liveSlots[0].costUsd < liveSlots[1].costUsd
                ? <span className="text-green-700">Agent A is cheaper by ${(liveSlots[1].costUsd - liveSlots[0].costUsd).toFixed(4)}</span>
                : <span className="text-green-700">Agent B is cheaper by ${(liveSlots[0].costUsd - liveSlots[1].costUsd).toFixed(4)}</span>
              }
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
