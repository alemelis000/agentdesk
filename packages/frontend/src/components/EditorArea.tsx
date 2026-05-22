import { IconFileCode, IconX } from '@tabler/icons-react'
import clsx from 'clsx'
import { lazy, Suspense } from 'react'
import { useSandboxStore } from '../store/sandbox'

const MonacoEditor = lazy(() => import('./MonacoEditor').then((module) => ({ default: module.MonacoEditor })))

export function EditorArea() {
  const openFiles = useSandboxStore((state) => state.openFiles)
  const activeFile = useSandboxStore((state) => state.activeFile)
  const setActiveFile = useSandboxStore((state) => state.setActiveFile)
  const closeFile = useSandboxStore((state) => state.closeFile)
  const saveFile = useSandboxStore((state) => state.saveFile)
  const activeOpenFile = openFiles.find((file) => file.path === activeFile)

  return (
    <section className="flex h-full min-w-0 flex-1 flex-col border-r border-agent-border bg-white">
      <div className="flex h-8 shrink-0 items-center overflow-hidden border-b border-agent-border bg-white">
        {openFiles.map((file) => (
          <div
            key={file.path}
            className={clsx(
              'flex h-full items-center gap-1.5 border-r border-agent-border px-3 font-mono text-[11px] text-agent-muted hover:bg-agent-soft',
              file.path === activeFile && 'border-t-2 border-t-agent-ink bg-white text-agent-ink',
            )}
          >
            <button type="button" className="flex min-w-0 flex-1 items-center gap-1.5" onClick={() => setActiveFile(file.path)}>
              <IconFileCode size={12} className="shrink-0" />
              <span className="truncate">{file.name}</span>
            </button>
            {file.isDirty && <span className="text-violet-700">●</span>}
            <button
              type="button"
              className="rounded p-0.5 text-agent-faint hover:bg-agent-border hover:text-agent-ink"
              title={`Close ${file.name}`}
              onClick={(event) => {
                event.stopPropagation()
                if (file.isDirty && !window.confirm(`Save ${file.name} before closing? Press Cancel to discard local changes.`)) {
                  void closeFile(file.path, { discard: true })
                  return
                }
                void closeFile(file.path)
              }}
            >
              <IconX size={11} />
            </button>
          </div>
        ))}
        {openFiles.length === 0 && <div className="px-3 text-[11px] text-agent-faint">No file open</div>}
        {activeOpenFile && (
          <button
            type="button"
            className="ml-auto mr-2 rounded border border-agent-border px-2 py-0.5 text-[10px] text-agent-muted hover:bg-agent-soft hover:text-agent-ink disabled:opacity-40"
            disabled={!activeOpenFile.isDirty || activeOpenFile.isSaving}
            onClick={() => void saveFile(activeOpenFile.path)}
          >
            {activeOpenFile.isSaving ? 'Saving...' : activeOpenFile.isDirty ? 'Save' : 'Saved'}
          </button>
        )}
      </div>
      <div className="relative min-h-0 flex-1 overflow-hidden bg-white">
        <Suspense fallback={<div className="flex h-full items-center justify-center text-xs text-agent-muted">Loading editor...</div>}>
          <MonacoEditor />
        </Suspense>
      </div>
    </section>
  )
}
