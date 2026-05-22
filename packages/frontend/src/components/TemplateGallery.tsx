import { IconX, IconLayoutGrid, IconCheck } from '@tabler/icons-react'
import { useEffect, useState } from 'react'
import { agentdeskApi, type Template } from '../lib/api'

interface Props {
  onClose: () => void
}

const TAG_COLORS: Record<string, string> = {
  react: 'bg-blue-50 text-blue-700',
  typescript: 'bg-blue-50 text-blue-700',
  python: 'bg-yellow-50 text-yellow-700',
  api: 'bg-green-50 text-green-700',
  backend: 'bg-green-50 text-green-700',
  node: 'bg-emerald-50 text-emerald-700',
  javascript: 'bg-yellow-50 text-yellow-700',
  fullstack: 'bg-violet-50 text-violet-700',
  payments: 'bg-pink-50 text-pink-700',
  stripe: 'bg-pink-50 text-pink-700',
  cli: 'bg-orange-50 text-orange-700',
  tool: 'bg-orange-50 text-orange-700',
}

export function TemplateGallery({ onClose }: Props) {
  const [templates, setTemplates] = useState<Template[]>([])
  const [loading, setLoading] = useState(true)
  const [applying, setApplying] = useState<string | null>(null)
  const [applied, setApplied] = useState<string | null>(null)
  const [filter, setFilter] = useState('')

  useEffect(() => {
    void agentdeskApi.getTemplates()
      .then((r) => { setTemplates(r.templates); setLoading(false) })
  }, [])

  async function apply(id: string) {
    setApplying(id)
    try {
      await agentdeskApi.applyTemplate(id)
      setApplied(id)
      setTimeout(onClose, 800)
    } catch (e) {
      alert(e instanceof Error ? e.message : 'Failed to apply template')
    } finally {
      setApplying(null)
    }
  }

  const filtered = filter
    ? templates.filter((t) =>
        t.name.toLowerCase().includes(filter.toLowerCase()) ||
        t.tags.some((tag) => tag.includes(filter.toLowerCase()))
      )
    : templates

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6">
      <div className="flex max-h-[80vh] w-full max-w-2xl flex-col rounded-lg border border-agent-border bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-agent-border px-4 py-2.5">
          <div className="flex items-center gap-2 text-[12px] font-medium text-agent-ink">
            <IconLayoutGrid size={15} />
            Template Gallery
          </div>
          <button type="button" onClick={onClose} className="text-agent-muted hover:text-agent-ink">
            <IconX size={15} />
          </button>
        </div>

        <div className="border-b border-agent-border px-4 py-2">
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by name or tag…"
            className="w-full bg-transparent text-[12px] text-agent-ink outline-none placeholder:text-agent-faint"
          />
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading && <div className="text-center text-[12px] text-agent-muted py-8">Loading…</div>}
          <div className="grid grid-cols-2 gap-3">
            {filtered.map((t) => (
              <button
                key={t.id}
                type="button"
                disabled={applying === t.id}
                onClick={() => void apply(t.id)}
                className="group relative flex flex-col gap-2 rounded-lg border border-agent-border p-3.5 text-left hover:border-violet-300 hover:bg-violet-50/40 transition-colors disabled:opacity-60"
              >
                {applied === t.id && (
                  <div className="absolute inset-0 flex items-center justify-center rounded-lg bg-green-50">
                    <IconCheck size={24} className="text-green-600" />
                  </div>
                )}
                <div className="text-2xl">{t.icon}</div>
                <div>
                  <div className="text-[12px] font-medium text-agent-ink">{t.name}</div>
                  <div className="mt-0.5 text-[10px] text-agent-muted leading-4">{t.description}</div>
                </div>
                <div className="flex flex-wrap gap-1">
                  {t.tags.map((tag) => (
                    <span key={tag} className={`rounded px-1.5 py-px text-[9px] font-medium ${TAG_COLORS[tag] ?? 'bg-agent-soft text-agent-muted'}`}>
                      {tag}
                    </span>
                  ))}
                </div>
                {applying === t.id && (
                  <div className="absolute bottom-2 right-2 text-[9px] text-agent-muted animate-pulse">Applying…</div>
                )}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
