import Editor, { type BeforeMount } from '@monaco-editor/react'
import { useEffect, useMemo } from 'react'
import { useSandboxStore } from '../store/sandbox'

const beforeMount: BeforeMount = (monaco) => {
  monaco.editor.defineTheme('agentdesk-light', {
    base: 'vs',
    inherit: true,
    rules: [],
    colors: {
      'editor.background': '#ffffff',
      'editor.lineHighlightBackground': '#faf9f7',
      'editorLineNumber.foreground': '#a09f9a',
      'editorCursor.foreground': '#7c3aed',
      'editor.selectionBackground': '#ede9fe',
    },
  })
}

export function MonacoEditor() {
  const activeFile = useSandboxStore((state) => state.activeFile)
  const openFiles = useSandboxStore((state) => state.openFiles)
  const setFileContent = useSandboxStore((state) => state.setFileContent)
  const saveFile = useSandboxStore((state) => state.saveFile)

  const activeOpenFile = useMemo(() => openFiles.find((file) => file.path === activeFile), [activeFile, openFiles])

  useEffect(() => {
    if (!activeOpenFile?.isDirty || activeOpenFile.isSaving) return

    const saveTimer = window.setTimeout(() => {
      void saveFile(activeOpenFile.path)
    }, 800)

    return () => window.clearTimeout(saveTimer)
  }, [activeOpenFile?.content, activeOpenFile?.isDirty, activeOpenFile?.isSaving, activeOpenFile?.path, saveFile])

  if (!activeOpenFile) {
    return <div className="flex h-full flex-1 items-center justify-center text-xs text-agent-muted">Open a file from the live workspace.</div>
  }

  return (
    <>
      <Editor
        path={activeOpenFile.path}
        language={activeOpenFile.language}
        value={activeOpenFile.content}
        theme="agentdesk-light"
        beforeMount={beforeMount}
        onChange={(value) => setFileContent(activeOpenFile.path, value ?? '')}
        options={{
          fontSize: 12,
          lineHeight: 18,
          fontFamily: "'SF Mono', 'Fira Code', Consolas, monospace",
          minimap: { enabled: false },
          scrollBeyondLastLine: false,
          renderLineHighlight: 'line',
          padding: { top: 14, bottom: 14 },
          glyphMargin: false,
          folding: false,
          lineNumbersMinChars: 3,
          overviewRulerLanes: 0,
          hideCursorInOverviewRuler: true,
          scrollbar: {
            verticalScrollbarSize: 8,
            horizontalScrollbarSize: 8,
          },
        }}
      />
      <div className="pointer-events-none absolute bottom-2 right-3 rounded border border-agent-border bg-white px-2 py-1 text-[10px] text-agent-muted shadow-sm">
        {activeOpenFile.error ? activeOpenFile.error : activeOpenFile.isSaving ? 'Saving...' : activeOpenFile.isDirty ? 'Unsaved changes' : 'Saved'}
      </div>
    </>
  )
}
