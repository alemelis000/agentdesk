import { IconChevronRight, IconFileCode, IconFolder, IconFolderOpen, IconLock, IconRefresh } from '@tabler/icons-react'
import clsx from 'clsx'
import { useMemo, useState } from 'react'
import { useSandboxStore, type FileNode } from '../store/sandbox'

interface TreeNodeProps {
  node: FileNode
  depth?: number
  expanded: Set<string>
  toggleExpanded: (path: string) => void
}

function collectFolderPaths(nodes: FileNode[], depth = 0, maxDepth = 2): string[] {
  return nodes.flatMap((node) => {
    if (node.type !== 'folder') return []
    const childPaths = depth < maxDepth ? collectFolderPaths(node.children ?? [], depth + 1, maxDepth) : []
    return [node.path, ...childPaths]
  })
}

function TreeNode({ node, depth = 0, expanded, toggleExpanded }: TreeNodeProps) {
  const activeFile = useSandboxStore((state) => state.activeFile)
  const openFile = useSandboxStore((state) => state.openFile)
  const isFolder = node.type === 'folder'
  const isActive = activeFile === node.path
  const isExpanded = isFolder && expanded.has(node.path)
  const childCount = node.children?.length ?? 0

  const Icon = isFolder ? (isExpanded ? IconFolderOpen : IconFolder) : node.locked ? IconLock : IconFileCode

  return (
    <>
      <button
        type="button"
        className={clsx(
          'flex w-full items-center gap-1.5 px-3 py-1 text-left font-mono text-[11.5px] transition hover:bg-agent-soft hover:text-agent-ink',
          isFolder ? 'font-medium text-agent-ink' : 'text-agent-muted',
          node.locked && 'opacity-40',
          isActive && 'bg-agent-soft text-agent-ink',
        )}
        style={{ paddingLeft: `${12 + depth * 12}px` }}
        onClick={() => {
          if (isFolder) {
            toggleExpanded(node.path)
            return
          }
          if (!isFolder && !node.locked) void openFile(node.path)
        }}
      >
        {isFolder ? (
          <IconChevronRight size={12} className={clsx('shrink-0 transition-transform', isExpanded && 'rotate-90')} />
        ) : (
          <span className="w-3 shrink-0" />
        )}
        <Icon size={14} strokeWidth={1.7} />
        <span className="truncate">{node.name}</span>
        {isFolder && <span className="ml-auto text-[9px] text-agent-faint">{childCount}</span>}
      </button>

      {isExpanded &&
        node.children?.map((child) => (
          <TreeNode key={child.path} node={child} depth={depth + 1} expanded={expanded} toggleExpanded={toggleExpanded} />
        ))}
    </>
  )
}

export function FileTree() {
  const files = useSandboxStore((state) => state.files)
  const fileLoadingPath = useSandboxStore((state) => state.fileLoadingPath)
  const connectionError = useSandboxStore((state) => state.connectionError)
  const refreshFiles = useSandboxStore((state) => state.refreshFiles)
  const [manualExpandedPaths, setManualExpandedPaths] = useState<Set<string> | null>(null)
  const initialExpandedPaths = useMemo(() => collectFolderPaths(files), [files])
  const expandedPaths = useMemo(() => manualExpandedPaths ?? new Set(initialExpandedPaths), [initialExpandedPaths, manualExpandedPaths])

  const toggleExpanded = (path: string) => {
    setManualExpandedPaths((current) => {
      const next = new Set(current ?? initialExpandedPaths)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }

  return (
    <aside className="flex h-full w-full shrink-0 flex-col border-r border-agent-border bg-white">
      <div className="flex items-center justify-between border-b border-agent-border px-3 py-2 text-[10px] font-medium uppercase tracking-[0.07em] text-agent-muted">
        <span className="flex items-center gap-1.5">
          <IconFolder size={12} />
          workspace
        </span>
        <button type="button" className="rounded p-1 hover:bg-agent-soft hover:text-agent-ink" title="Refresh workspace" onClick={() => void refreshFiles()}>
          <IconRefresh size={12} />
        </button>
      </div>
      <nav className="flex-1 overflow-y-auto py-1">
        {files.length > 0 ? (
          files.map((node) => <TreeNode key={node.path} node={node} expanded={expandedPaths} toggleExpanded={toggleExpanded} />)
        ) : (
          <div className="px-3 py-3 text-[11px] leading-4 text-agent-faint">Waiting for backend file tree...</div>
        )}
        {fileLoadingPath && <div className="px-3 py-2 font-mono text-[10px] text-violet-700">Opening {fileLoadingPath}...</div>}
        {connectionError && <div className="px-3 py-2 text-[10px] leading-4 text-red-600">{connectionError}</div>}
      </nav>
    </aside>
  )
}
