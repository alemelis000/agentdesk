import { IconSearch, IconX, IconRegex, IconLetterCase } from '@tabler/icons-react'
import { useEffect, useRef, useState } from 'react'
import { agentdeskApi, type SearchResult } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

interface Props {
  onClose: () => void
}

export function SearchPanel({ onClose }: Props) {
  const [query, setQuery] = useState('')
  const [useRegex, setUseRegex] = useState(false)
  const [caseSensitive, setCaseSensitive] = useState(false)
  const [results, setResults] = useState<SearchResult[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const openFile = useSandboxStore((s) => s.openFile)

  useEffect(() => { inputRef.current?.focus() }, [])

  useEffect(() => {
    if (!query.trim()) { setResults([]); return }
    const timer = setTimeout(() => { void doSearch() }, 300)
    return () => clearTimeout(timer)
  }, [query, useRegex, caseSensitive])

  async function doSearch() {
    setLoading(true)
    setError(null)
    try {
      const { results: r } = await agentdeskApi.searchFiles(query, { regex: useRegex, case_sensitive: caseSensitive })
      setResults(r)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Search failed')
    } finally {
      setLoading(false)
    }
  }

  function highlight(text: string, start: number, end: number) {
    return (
      <>
        {text.slice(0, start)}
        <mark className="bg-yellow-200 text-agent-ink rounded-[2px]">{text.slice(start, end)}</mark>
        {text.slice(end)}
      </>
    )
  }

  const grouped = results.reduce<Record<string, SearchResult[]>>((acc, r) => {
    ;(acc[r.path] ??= []).push(r)
    return acc
  }, {})

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center gap-1 border-b border-agent-border px-2 py-1.5">
        <IconSearch size={13} className="shrink-0 text-agent-muted" />
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search in workspace…"
          className="flex-1 bg-transparent text-[12px] text-agent-ink outline-none placeholder:text-agent-faint"
        />
        <button
          type="button"
          onClick={() => setUseRegex((v) => !v)}
          className={`rounded px-1 py-0.5 text-[10px] ${useRegex ? 'bg-violet-100 text-violet-700' : 'text-agent-muted hover:bg-agent-soft'}`}
          title="Use regex"
        >
          <IconRegex size={12} />
        </button>
        <button
          type="button"
          onClick={() => setCaseSensitive((v) => !v)}
          className={`rounded px-1 py-0.5 ${caseSensitive ? 'bg-violet-100 text-violet-700' : 'text-agent-muted hover:bg-agent-soft'}`}
          title="Case sensitive"
        >
          <IconLetterCase size={12} />
        </button>
        <button type="button" onClick={onClose} className="text-agent-muted hover:text-agent-ink">
          <IconX size={13} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto text-[11px]">
        {loading && <div className="p-3 text-agent-muted">Searching…</div>}
        {error && <div className="p-3 text-red-500">{error}</div>}
        {!loading && query && results.length === 0 && <div className="p-3 text-agent-faint">No results</div>}

        {Object.entries(grouped).map(([filePath, hits]) => (
          <div key={filePath} className="border-b border-agent-border last:border-0">
            <div className="sticky top-0 bg-agent-soft px-2.5 py-1 font-medium text-[10px] text-agent-muted truncate">
              {filePath.replace('/workspace/', '')}
              <span className="ml-1.5 text-agent-faint">{hits.length}</span>
            </div>
            {hits.map((r) => (
              <button
                key={`${r.path}:${r.line}`}
                type="button"
                onClick={() => void openFile(r.path)}
                className="flex w-full items-start gap-2 px-2.5 py-1 hover:bg-agent-soft text-left"
              >
                <span className="w-8 shrink-0 text-right text-agent-faint font-mono">{r.line}</span>
                <span className="truncate font-mono text-agent-ink">
                  {highlight(r.content.trimStart(), r.match_start - (r.content.length - r.content.trimStart().length), r.match_end - (r.content.length - r.content.trimStart().length))}
                </span>
              </button>
            ))}
          </div>
        ))}

        {results.length >= 500 && (
          <div className="p-2 text-center text-[10px] text-agent-faint">Showing first 500 results</div>
        )}
      </div>
    </div>
  )
}
