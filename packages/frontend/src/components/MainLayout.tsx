import { useState } from 'react'
import { Group, Panel, Separator, type Layout } from 'react-resizable-panels'
import { EditorArea } from './EditorArea'
import { FileTree } from './FileTree'
import { RightPanel } from './RightPanel'

const layoutStorageKey = 'agentdesk:main-layout:v3'
const defaultLayout: Layout = { files: 24, editor: 36, sidecar: 40 }

function loadLayout(): Layout {
  try {
    const saved = window.localStorage.getItem(layoutStorageKey)
    return saved ? (JSON.parse(saved) as Layout) : defaultLayout
  } catch {
    return defaultLayout
  }
}

export function MainLayout() {
  const [initialLayout] = useState(loadLayout)

  return (
    <main className="relative min-h-0 flex-1 overflow-hidden">
      <Group
        orientation="horizontal"
        className="h-full"
        defaultLayout={initialLayout}
        onLayoutChanged={(layout) => window.localStorage.setItem(layoutStorageKey, JSON.stringify(layout))}
      >
        <Panel id="files" className="min-w-0" defaultSize="24%" minSize="16%" maxSize="36%">
          <FileTree />
        </Panel>
        <Separator className="group relative w-2 cursor-col-resize bg-agent-border/60 transition hover:bg-violet-200">
          <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-agent-border-strong group-hover:bg-violet-500" />
        </Separator>
        <Panel id="editor" className="min-w-0" defaultSize="36%" minSize="22%" maxSize="52%">
          <EditorArea />
        </Panel>
        <Separator className="group relative w-2 cursor-col-resize bg-agent-border/60 transition hover:bg-violet-200">
          <span className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-agent-border-strong group-hover:bg-violet-500" />
        </Separator>
        <Panel id="sidecar" className="min-w-0" defaultSize="40%" minSize="26%" maxSize="62%">
          <RightPanel />
        </Panel>
      </Group>
    </main>
  )
}
