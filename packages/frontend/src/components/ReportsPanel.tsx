import { useEffect, useState } from 'react'
import { agentdeskApi, type SessionReport } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

export function ReportsPanel() {
  const [reports, setReports] = useState<SessionReport[]>([])
  const [generating, setGenerating] = useState(false)
  const sessionId = useSandboxStore((s) => s.sessionId)

  async function refresh() {
    try {
      const data = await agentdeskApi.getReports()
      setReports(data.reports)
    } catch { /* ignore */ }
  }

  useEffect(() => { void refresh() }, [])

  async function handleGenerate() {
    if (!sessionId) return
    setGenerating(true)
    try {
      await agentdeskApi.generateReport(sessionId)
      await refresh()
    } catch { /* ignore */ }
    setGenerating(false)
  }

  return (
    <div className="flex flex-col gap-2.5 overflow-auto p-3">
      <div className="flex items-center justify-between">
        <span className="text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">
          Session Reports
        </span>
        <button
          type="button"
          disabled={generating || !sessionId}
          onClick={() => void handleGenerate()}
          className="rounded border border-agent-border bg-agent-soft px-2 py-0.5 text-[9px] text-agent-muted hover:text-agent-ink disabled:opacity-40"
        >
          {generating ? 'Generating…' : 'Generate current'}
        </button>
      </div>

      {reports.length === 0 && (
        <p className="text-[9px] text-agent-faint">
          No reports yet. Click "Generate current" to create one for this session.
        </p>
      )}

      {reports.map((r) => (
        <div key={r.session_id} className="flex flex-col gap-1 rounded border border-agent-border bg-white p-2">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[9px] font-medium text-agent-ink">{r.session_id}</span>
            {r.has_html && (
              <a
                href={agentdeskApi.getReportHtmlUrl(r.session_id)}
                target="_blank"
                rel="noreferrer"
                className="rounded border border-blue-200 bg-blue-50 px-1.5 py-0.5 text-[9px] font-medium text-blue-700 hover:bg-blue-100"
              >
                View HTML
              </a>
            )}
          </div>
          {r.started_at && (
            <span className="text-[8.5px] text-agent-faint">
              {r.started_at.slice(0, 19).replace('T', ' ')}
            </span>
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
