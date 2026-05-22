import { IconX, IconGitCompare } from '@tabler/icons-react'
import { useEffect, useRef, useState } from 'react'
import { agentdeskApi } from '../lib/api'

interface DiffFile { path: string; before: string; after: string }

interface Props {
  snapshotId: string
  onClose: () => void
}

export function SnapshotDiffModal({ snapshotId, onClose }: Props) {
  const [files, setFiles] = useState<DiffFile[]>([])
  const [activeIdx, setActiveIdx] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const editorContainerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    void agentdeskApi.getSnapshotDiff(snapshotId)
      .then((r) => { setFiles(r.files); setLoading(false) })
      .catch((e) => { setError(e instanceof Error ? e.message : 'Failed'); setLoading(false) })
  }, [snapshotId])

  useEffect(() => {
    if (!editorContainerRef.current || !files[activeIdx]) return
    const file = files[activeIdx]

    import('monaco-editor').then((monaco) => {
      if (!editorContainerRef.current) return
      editorContainerRef.current.innerHTML = ''
      const originalModel = monaco.editor.createModel(file.before, undefined, monaco.Uri.parse(`diff://before/${file.path}`))
      const modifiedModel = monaco.editor.createModel(file.after, undefined, monaco.Uri.parse(`diff://after/${file.path}`))
      monaco.editor.createDiffEditor(editorContainerRef.current, {
        readOnly: true,
        renderSideBySide: true,
        theme: 'vs',
        fontSize: 12,
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
      }).setModel({ original: originalModel, modified: modifiedModel })
    })

    return () => {
      import('monaco-editor').then((monaco) => {
        monaco.editor.getModels()
          .filter((m) => m.uri.toString().startsWith('diff://'))
          .forEach((m) => m.dispose())
      })
    }
  }, [files, activeIdx])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-6">
      <div className="flex h-[80vh] w-full max-w-5xl flex-col rounded-lg border border-agent-border bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-agent-border px-4 py-2.5">
          <div className="flex items-center gap-2 text-[12px] font-medium text-agent-ink">
            <IconGitCompare size={15} />
            Snapshot diff — {snapshotId}
          </div>
          <button type="button" onClick={onClose} className="text-agent-muted hover:text-agent-ink">
            <IconX size={15} />
          </button>
        </div>

        {files.length > 1 && (
          <div className="flex gap-px overflow-x-auto border-b border-agent-border bg-agent-soft px-2 py-1">
            {files.map((f, i) => (
              <button
                key={f.path}
                type="button"
                onClick={() => setActiveIdx(i)}
                className={`rounded px-2 py-0.5 text-[10px] font-mono truncate max-w-[180px] ${i === activeIdx ? 'bg-white text-agent-ink shadow-sm' : 'text-agent-muted hover:bg-white/60'}`}
                title={f.path}
              >
                {f.path.split('/').pop()}
              </button>
            ))}
          </div>
        )}

        <div className="flex-1 overflow-hidden">
          {loading && <div className="flex h-full items-center justify-center text-[12px] text-agent-muted">Loading diff…</div>}
          {error && <div className="flex h-full items-center justify-center text-[12px] text-red-500">{error}</div>}
          {!loading && !error && files.length === 0 && (
            <div className="flex h-full items-center justify-center text-[12px] text-agent-faint">No changes in this snapshot</div>
          )}
          {!loading && !error && files.length > 0 && (
            <div ref={editorContainerRef} className="h-full w-full" />
          )}
        </div>
      </div>
    </div>
  )
}
