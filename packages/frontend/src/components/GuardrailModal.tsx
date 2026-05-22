import { IconAlertTriangle } from '@tabler/icons-react'
import { motion } from 'framer-motion'
import { agentdeskApi } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

export function GuardrailModal() {
  const guardrailPending = useSandboxStore((state) => state.guardrailPending)
  const setGuardrailPending = useSandboxStore((state) => state.setGuardrailPending)

  if (!guardrailPending) return null

  const respond = async (allow: boolean) => {
    setGuardrailPending(null)
    await agentdeskApi.respondGuardrail(allow).catch(() => undefined)
  }

  return (
    <div className="absolute inset-0 z-20 flex items-center justify-center bg-black/40">
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 6 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        className="w-[230px] rounded-[10px] border border-agent-border-strong bg-white px-5 py-4 shadow-xl"
      >
        <div className="mb-1 flex items-center gap-1.5 text-xs font-medium text-agent-ink">
          <IconAlertTriangle size={14} className="text-red-600" />
          Command blocked
        </div>
        <p className="mb-2 text-[10px] text-agent-muted">{guardrailPending.reason}</p>
        <div className="mb-3 break-all rounded border border-red-200 bg-red-50 px-2 py-1.5 font-mono text-[10px] text-red-600">
          {guardrailPending.command}
        </div>
        <div className="flex gap-2">
          <button type="button" className="guardrail-button border-agent-border-strong text-agent-muted" onClick={() => void respond(false)}>
            Deny
          </button>
          <button type="button" className="guardrail-button border-agent-ink bg-agent-ink text-white" onClick={() => void respond(true)}>
            Allow
          </button>
        </div>
      </motion.div>
    </div>
  )
}
