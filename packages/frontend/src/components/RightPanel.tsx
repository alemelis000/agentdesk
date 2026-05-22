import {
  IconHistory,
  IconNetwork,
  IconDeviceLaptop,
  IconTerminal2,
  IconShield,
  IconBrain,
  IconFileText,
  IconSettings,
  IconBulb,
} from '@tabler/icons-react'
import clsx from 'clsx'
import { type ComponentType, lazy, Suspense, useMemo, useState } from 'react'
import { BrowserPreview } from './BrowserPreview'
import { NetworkPanel } from './NetworkPanel'
import { SnapshotDiffModal } from './SnapshotDiffModal'
import { MockingPanel } from './MockingPanel'
import { MemoryPanel } from './MemoryPanel'
import { ReportsPanel } from './ReportsPanel'
import { SettingsPanel } from './SettingsPanel'
import { ProjectContextPanel } from './ProjectContextPanel'
import { useSandboxStore } from '../store/sandbox'
import { agentdeskApi } from '../lib/api'

type PanelId = 'preview' | 'terminal' | 'timeline' | 'network' | 'mocking' | 'memory' | 'reports' | 'context' | 'settings'

const tabs: Array<{ id: PanelId; label: string; icon: ComponentType<{ size?: number; className?: string }> }> = [
  { id: 'preview', label: 'View', icon: IconDeviceLaptop },
  { id: 'terminal', label: 'Term', icon: IconTerminal2 },
  { id: 'timeline', label: 'Time', icon: IconHistory },
  { id: 'network', label: 'Net', icon: IconNetwork },
  { id: 'mocking', label: 'Mock', icon: IconShield },
  { id: 'memory', label: 'Mem', icon: IconBrain },
  { id: 'reports', label: 'Rep', icon: IconFileText },
  { id: 'context', label: 'Ctx', icon: IconBulb },
  { id: 'settings', label: 'Set', icon: IconSettings },
]

const Terminal = lazy(() => import('./Terminal').then((m) => ({ default: m.Terminal })))

function Timeline() {
  const snapshots = useSandboxStore((s) => s.snapshots)
  const selectSnapshot = useSandboxStore((s) => s.selectSnapshot)
  const activeSnapshot = useMemo(() => snapshots.find((s) => s.state === 'now'), [snapshots])
  const [diffId, setDiffId] = useState<string | null>(null)

  async function rollback(id: string) {
    try {
      await agentdeskApi.rollbackSnapshot?.(id)
    } catch {
      // route may not exist without git; silently skip
    }
    selectSnapshot(id)
  }

  return (
    <div className="flex flex-1 flex-col gap-2.5 overflow-hidden p-3">
      <div className="flex items-center gap-1.5 text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">
        <IconHistory size={12} />
        snapshots
      </div>
      <div className="relative py-2">
        <div className="absolute left-1.5 right-1.5 top-[15px] h-px bg-agent-border" />
        <div className="relative z-10 flex justify-between">
          {snapshots.map((snap) => (
            <button
              key={snap.id}
              type="button"
              title={snap.label}
              className={clsx(
                'size-3.5 rounded-full border bg-white transition hover:scale-110',
                snap.state === 'done' && 'border-violet-600 bg-violet-600',
                snap.state === 'now' && 'border-agent-ink bg-agent-ink',
                snap.state === 'future' && 'border-agent-border opacity-25',
              )}
              disabled={snap.state === 'future'}
              onClick={() => void rollback(snap.id)}
            />
          ))}
        </div>
        <div className="mt-1 flex justify-between">
          {snapshots.map((snap) => (
            <span key={snap.id} className="w-3.5 truncate text-center font-mono text-[8.5px] text-agent-faint">
              {snap.id.slice(0, 3)}
            </span>
          ))}
        </div>
      </div>
      <div className="rounded-md bg-agent-soft px-2.5 py-2">
        <div className="mb-1 text-[9px] font-medium uppercase tracking-[0.06em] text-agent-muted">last snapshot</div>
        <div className="font-mono text-[10px] text-agent-ink">
          {activeSnapshot ? `${activeSnapshot.label} / ${activeSnapshot.timestamp}` : 'no snapshot selected'}
        </div>
        {activeSnapshot?.hash && (
          <button
            type="button"
            onClick={() => setDiffId(activeSnapshot.hash!)}
            className="mt-1.5 rounded border border-agent-border bg-white px-2 py-0.5 text-[9px] text-agent-muted hover:text-agent-ink"
          >
            View diff
          </button>
        )}
      </div>
      <p className="text-[9px] leading-4 text-agent-faint">
        Snapshots are created before each write or command. Click a dot to roll back. "View diff" shows changed files.
      </p>
      {diffId && <SnapshotDiffModal snapshotId={diffId} onClose={() => setDiffId(null)} />}
    </div>
  )
}

export function RightPanel() {
  const [activePanel, setActivePanel] = useState<PanelId>('preview')

  return (
    <aside className="flex h-full w-full shrink-0 flex-col bg-white">
      <div className="flex h-8 shrink-0 border-b border-agent-border">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={clsx(
              'flex flex-1 items-center justify-center border-r border-agent-border text-[10px] font-medium uppercase tracking-[0.06em] text-agent-muted hover:bg-agent-soft last:border-r-0',
              activePanel === tab.id && 'border-b-2 border-b-agent-ink text-agent-ink',
            )}
            onClick={() => setActivePanel(tab.id)}
          >
            <tab.icon size={10} className="mr-0.5 shrink-0" />
            {tab.label}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-hidden">
        {activePanel === 'preview' && <BrowserPreview />}
        {activePanel === 'terminal' && (
          <Suspense fallback={<div className="p-3 text-[10px] text-agent-muted">Loading terminal…</div>}>
            <Terminal websocketEnabled />
          </Suspense>
        )}
        {activePanel === 'timeline' && <Timeline />}
        {activePanel === 'network' && <NetworkPanel />}
        {activePanel === 'mocking' && <MockingPanel />}
        {activePanel === 'memory' && <MemoryPanel />}
        {activePanel === 'reports' && <ReportsPanel />}
        {activePanel === 'context' && <ProjectContextPanel />}
        {activePanel === 'settings' && <SettingsPanel />}
      </div>
    </aside>
  )
}
