import { useEffect, useState } from 'react'
import { agentdeskApi, type MemoryEntry } from '../lib/api'

export function MemoryPanel() {
  const [memory, setMemory] = useState<Record<string, MemoryEntry>>({})
  const [newKey, setNewKey] = useState('')
  const [newValue, setNewValue] = useState('')
  const [loading, setLoading] = useState(false)

  async function refresh() {
    try {
      const data = await agentdeskApi.getMemory()
      setMemory(data.memory)
    } catch { /* ignore */ }
  }

  useEffect(() => { void refresh() }, [])

  async function handleSet() {
    if (!newKey.trim()) return
    setLoading(true)
    try {
      let parsed: unknown = newValue
      try { parsed = JSON.parse(newValue) } catch { /* keep as string */ }
      await agentdeskApi.setMemoryKey(newKey.trim(), parsed)
      setNewKey('')
      setNewValue('')
      await refresh()
    } catch { /* ignore */ }
    setLoading(false)
  }

  async function handleDelete(key: string) {
    await agentdeskApi.deleteMemoryKey(key)
    await refresh()
  }

  const entries = Object.entries(memory)

  return (
    <div className="flex flex-col gap-2.5 overflow-auto p-3">
      <div className="flex items-center gap-1.5 text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">
        Memory
        <span className="rounded-full bg-agent-soft px-1.5 tabular-nums text-agent-muted">{entries.length}</span>
      </div>

      {/* Add new entry */}
      <div className="flex flex-col gap-1 rounded border border-dashed border-agent-border p-2">
        <input
          value={newKey}
          onChange={(e) => setNewKey(e.target.value)}
          placeholder="key"
          className="rounded border border-agent-border bg-white px-2 py-1 text-[10px] outline-none focus:border-agent-ink"
        />
        <input
          value={newValue}
          onChange={(e) => setNewValue(e.target.value)}
          placeholder="value (string or JSON)"
          className="rounded border border-agent-border bg-white px-2 py-1 text-[10px] outline-none focus:border-agent-ink"
        />
        <button
          type="button"
          disabled={loading || !newKey.trim()}
          onClick={() => void handleSet()}
          className="rounded bg-agent-ink px-2 py-1 text-[10px] font-medium text-white disabled:opacity-40"
        >
          Set
        </button>
      </div>

      {/* Memory entries */}
      {entries.length === 0 && (
        <p className="text-[9px] text-agent-faint">No memory entries. Use the agent_memory MCP tool or the form above.</p>
      )}
      {entries.map(([key, entry]) => (
        <div key={key} className="flex flex-col gap-0.5 rounded bg-agent-soft px-2.5 py-2">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] font-medium text-agent-ink">{key}</span>
            <button
              type="button"
              onClick={() => void handleDelete(key)}
              className="text-[9px] text-red-400 hover:text-red-600"
            >
              ✕
            </button>
          </div>
          <span className="font-mono text-[9px] text-agent-muted break-all">
            {JSON.stringify(entry.value).slice(0, 120)}
          </span>
          {entry.ttl_remaining !== null && (
            <span className="text-[8.5px] text-agent-faint">TTL: {entry.ttl_remaining}s</span>
          )}
        </div>
      ))}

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
