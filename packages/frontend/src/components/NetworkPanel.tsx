import { IconNetwork, IconTrash, IconRefresh } from '@tabler/icons-react'
import { useEffect, useState } from 'react'
import { agentdeskApi, type NetworkRequest } from '../lib/api'

function statusColor(status: number | null) {
  if (!status) return 'text-agent-faint'
  if (status < 300) return 'text-green-600'
  if (status < 400) return 'text-yellow-600'
  return 'text-red-500'
}

function methodColor(method: string) {
  const colors: Record<string, string> = {
    GET: 'bg-blue-50 text-blue-700',
    POST: 'bg-green-50 text-green-700',
    PUT: 'bg-yellow-50 text-yellow-700',
    PATCH: 'bg-orange-50 text-orange-700',
    DELETE: 'bg-red-50 text-red-600',
  }
  return colors[method] ?? 'bg-agent-soft text-agent-muted'
}

function shortUrl(url: string) {
  try {
    const u = new URL(url)
    return `${u.hostname}${u.pathname}`
  } catch {
    return url
  }
}

export function NetworkPanel() {
  const [requests, setRequests] = useState<NetworkRequest[]>([])
  const [loading, setLoading] = useState(false)

  async function load() {
    setLoading(true)
    try {
      const { requests: r } = await agentdeskApi.getNetworkRequests()
      setRequests(r)
    } finally {
      setLoading(false)
    }
  }

  async function clear() {
    await agentdeskApi.clearNetworkRequests()
    setRequests([])
  }

  useEffect(() => { void load() }, [])
  useEffect(() => {
    const id = setInterval(() => void load(), 3000)
    return () => clearInterval(id)
  }, [])

  return (
    <div className="flex h-full flex-col text-[11px]">
      <div className="flex items-center justify-between border-b border-agent-border px-2.5 py-1.5">
        <div className="flex items-center gap-1.5 text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">
          <IconNetwork size={12} />
          {requests.length} requests
        </div>
        <div className="flex gap-1">
          <button type="button" onClick={() => void load()} className="text-agent-muted hover:text-agent-ink">
            <IconRefresh size={13} className={loading ? 'animate-spin' : ''} />
          </button>
          <button type="button" onClick={() => void clear()} className="text-agent-muted hover:text-red-500">
            <IconTrash size={13} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto font-mono">
        {requests.length === 0 && (
          <div className="p-4 text-center text-[10px] text-agent-faint">
            No requests captured yet.<br />
            Enable mocking or run a command to see traffic.
          </div>
        )}
        {[...requests].reverse().map((r, i) => (
          <div key={i} className="flex items-center gap-2 border-b border-agent-border px-2.5 py-1 hover:bg-agent-soft">
            <span className={`shrink-0 rounded px-1 py-px text-[8px] font-medium ${methodColor(r.method)}`}>
              {r.method}
            </span>
            <span className={`w-8 shrink-0 text-right text-[10px] font-medium ${statusColor(r.status)}`}>
              {r.status ?? '—'}
            </span>
            <span className="flex-1 truncate text-agent-ink" title={r.url}>
              {shortUrl(r.url)}
            </span>
            <span className="shrink-0 text-agent-faint">{r.duration_ms}ms</span>
          </div>
        ))}
      </div>
    </div>
  )
}
