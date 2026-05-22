import {
  IconCode,
  IconTarget,
  IconNotes,
  IconGitCommit,
  IconRefresh,
  IconTrash,
} from '@tabler/icons-react'
import { type ReactNode, useEffect, useState } from 'react'
import { agentdeskApi } from '../lib/api'

type ProjectContextData = {
  codebase: {
    framework?: string
    stack: string[]
    entry_points: string[]
    top_level: string[]
    git?: { branch?: string; recent_commits: string[] }
  } | null
  goal: { text: string; context: string; set_at: string } | null
  notes: Array<{ text: string; category: string; added_at: string }>
  changelog: Array<{ file: string; action: string; at: string }>
}

function SectionHeader({ icon, label }: { icon: ReactNode; label: string }) {
  return (
    <div className="mb-2 flex items-center gap-1.5 text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">
      {icon}
      {label}
    </div>
  )
}

function Badge({
  children,
  variant = 'neutral',
}: {
  children: ReactNode
  variant?: 'green' | 'amber' | 'blue' | 'neutral'
}) {
  const cls =
    variant === 'green'
      ? 'border-green-200 bg-green-50 text-green-700'
      : variant === 'amber'
        ? 'border-amber-200 bg-amber-50 text-amber-700'
        : variant === 'blue'
          ? 'border-blue-200 bg-blue-50 text-blue-700'
          : 'border-agent-border bg-agent-soft text-agent-muted'
  return (
    <span className={`rounded border px-1.5 py-0.5 text-[9px] font-medium ${cls}`}>
      {children}
    </span>
  )
}

function Skeleton() {
  return <span className="inline-block h-3 w-20 animate-pulse rounded bg-agent-border opacity-60" />
}

function relativeTime(iso: string): string {
  try {
    const diff = Date.now() - new Date(iso).getTime()
    const mins = Math.floor(diff / 60_000)
    if (mins < 1) return 'just now'
    if (mins < 60) return `${mins}m ago`
    const hours = Math.floor(mins / 60)
    if (hours < 24) return `${hours}h ago`
    return `${Math.floor(hours / 24)}d ago`
  } catch {
    return ''
  }
}

const NOTE_CATEGORIES = ['general', 'architecture', 'gotcha', 'auth', 'database', 'api', 'testing'] as const
type NoteCategory = typeof NOTE_CATEGORIES[number]

export function ProjectContextPanel() {
  const [data, setData] = useState<ProjectContextData | null>(null)
  const [loading, setLoading] = useState(true)
  const [indexing, setIndexing] = useState(false)

  // Goal editing
  const [editingGoal, setEditingGoal] = useState(false)
  const [goalDraft, setGoalDraft] = useState('')
  const [goalContextDraft, setGoalContextDraft] = useState('')
  const [savingGoal, setSavingGoal] = useState(false)

  // Notes
  const [addingNote, setAddingNote] = useState(false)
  const [noteDraft, setNoteDraft] = useState('')
  const [noteCategory, setNoteCategory] = useState<NoteCategory>('general')
  const [savingNote, setSavingNote] = useState(false)
  const [clearConfirm, setClearConfirm] = useState(false)
  const [clearingNotes, setClearingNotes] = useState(false)

  async function fetchContext(reindex = false) {
    if (reindex) setIndexing(true)
    else setLoading(true)
    try {
      const result = await agentdeskApi.getProjectContext(reindex)
      setData(result)
    } catch { /* ignore */ }
    finally {
      setLoading(false)
      setIndexing(false)
    }
  }

  useEffect(() => { void fetchContext() }, [])

  async function handleSaveGoal() {
    setSavingGoal(true)
    try {
      await agentdeskApi.setProjectGoal(goalDraft, goalContextDraft)
      setData((d) => d ? { ...d, goal: { text: goalDraft, context: goalContextDraft, set_at: new Date().toISOString() } } : d)
      setEditingGoal(false)
    } catch { /* ignore */ }
    setSavingGoal(false)
  }

  function startEditGoal() {
    setGoalDraft(data?.goal?.text ?? '')
    setGoalContextDraft(data?.goal?.context ?? '')
    setEditingGoal(true)
  }

  async function handleAddNote() {
    if (!noteDraft.trim()) return
    setSavingNote(true)
    try {
      await agentdeskApi.addProjectNote(noteDraft.trim(), noteCategory)
      setNoteDraft('')
      setNoteCategory('general')
      setAddingNote(false)
      await fetchContext()
    } catch { /* ignore */ }
    setSavingNote(false)
  }

  async function handleClearNotes() {
    if (!clearConfirm) {
      setClearConfirm(true)
      return
    }
    setClearingNotes(true)
    try {
      await agentdeskApi.clearProjectNotes()
      setData((d) => d ? { ...d, notes: [] } : d)
    } catch { /* ignore */ }
    setClearingNotes(false)
    setClearConfirm(false)
  }

  const codebase = data?.codebase
  const goal = data?.goal
  const notes = (data?.notes ?? []).slice(0, 10)
  const changelog = (data?.changelog ?? []).slice(0, 10)

  return (
    <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-3 text-[10px]">

      {/* Codebase */}
      <section>
        <SectionHeader icon={<IconCode size={12} />} label="Codebase" />
        <div className="flex flex-col gap-2 rounded-md bg-agent-soft p-2.5">
          {loading ? (
            <div className="flex gap-2"><Skeleton /><Skeleton /></div>
          ) : codebase ? (
            <>
              <div className="flex flex-wrap items-center gap-1.5">
                {codebase.framework && <Badge variant="green">{codebase.framework}</Badge>}
                {codebase.stack.map((s) => (
                  <span key={s} className="rounded border border-agent-border bg-white px-1.5 py-0.5 text-[9px] text-agent-muted">
                    {s}
                  </span>
                ))}
              </div>
              {codebase.entry_points.length > 0 && (
                <div>
                  <div className="mb-0.5 text-[9px] text-agent-muted">Entry points</div>
                  <ul className="flex flex-col gap-0.5">
                    {codebase.entry_points.map((ep) => (
                      <li key={ep} className="truncate font-mono text-[9px] text-agent-ink">{ep}</li>
                    ))}
                  </ul>
                </div>
              )}
              {codebase.git && (
                <div className="text-[9px] text-agent-muted">
                  <span className="font-mono text-agent-ink">{codebase.git.branch ?? 'unknown'}</span>
                  {codebase.git.recent_commits[0] && (
                    <span className="ml-1.5 truncate">{codebase.git.recent_commits[0]}</span>
                  )}
                </div>
              )}
            </>
          ) : (
            <span className="text-[9px] text-agent-faint">No codebase info. Click Re-index to scan.</span>
          )}
          <button
            type="button"
            disabled={indexing}
            onClick={() => void fetchContext(true)}
            className="flex w-fit items-center gap-1 rounded border border-agent-border bg-white px-2 py-1 text-[9px] text-agent-muted hover:text-agent-ink disabled:opacity-50"
          >
            <IconRefresh size={10} className={indexing ? 'animate-spin' : ''} />
            {indexing ? 'Indexing…' : 'Re-index'}
          </button>
        </div>
      </section>

      {/* Current Goal */}
      <section>
        <SectionHeader icon={<IconTarget size={12} />} label="Current Goal" />
        <div className="flex flex-col gap-2 rounded-md bg-agent-soft p-2.5">
          {loading ? (
            <Skeleton />
          ) : editingGoal ? (
            <>
              <textarea
                value={goalDraft}
                onChange={(e) => setGoalDraft(e.target.value)}
                rows={3}
                placeholder="Describe the current goal…"
                className="w-full resize-none rounded border border-agent-border bg-white px-2 py-1.5 text-[10px] text-agent-ink outline-none focus:border-violet-400"
              />
              <input
                value={goalContextDraft}
                onChange={(e) => setGoalContextDraft(e.target.value)}
                placeholder="Constraints / context (optional)"
                className="w-full rounded border border-agent-border bg-white px-2 py-1 text-[10px] text-agent-ink outline-none focus:border-violet-400"
              />
              <div className="flex gap-1">
                <button
                  type="button"
                  disabled={savingGoal}
                  onClick={() => void handleSaveGoal()}
                  className="rounded bg-agent-ink px-2 py-1 text-[9px] font-medium text-white disabled:opacity-50"
                >
                  {savingGoal ? 'Saving…' : 'Save'}
                </button>
                <button
                  type="button"
                  onClick={() => setEditingGoal(false)}
                  className="rounded border border-agent-border bg-white px-2 py-1 text-[9px] text-agent-muted hover:text-agent-ink"
                >
                  Cancel
                </button>
              </div>
            </>
          ) : (
            <>
              {goal ? (
                <div
                  role="button"
                  tabIndex={0}
                  onClick={startEditGoal}
                  onKeyDown={(e) => e.key === 'Enter' && startEditGoal()}
                  className="cursor-pointer rounded border border-transparent p-1 text-[10px] text-agent-ink hover:border-agent-border hover:bg-white"
                  title="Click to edit"
                >
                  {goal.text}
                  {goal.context && (
                    <div className="mt-0.5 text-[9px] text-agent-muted">{goal.context}</div>
                  )}
                  <div className="mt-0.5 text-[8.5px] text-agent-faint">{relativeTime(goal.set_at)}</div>
                </div>
              ) : (
                <span className="text-[9px] text-agent-faint">No goal set.</span>
              )}
              <button
                type="button"
                onClick={startEditGoal}
                className="w-fit rounded border border-agent-border bg-white px-2 py-1 text-[9px] text-agent-muted hover:text-agent-ink"
              >
                {goal ? 'Edit goal' : 'Set goal'}
              </button>
            </>
          )}
        </div>
      </section>

      {/* Project Notes */}
      <section>
        <SectionHeader icon={<IconNotes size={12} />} label="Project Notes" />
        <div className="flex flex-col gap-2 rounded-md bg-agent-soft p-2.5">
          {loading ? (
            <Skeleton />
          ) : notes.length > 0 ? (
            <ul className="flex flex-col gap-1.5">
              {notes.map((note, i) => (
                <li key={i} className="flex items-start gap-1.5 rounded bg-white px-2 py-1.5">
                  <Badge variant="blue">{note.category}</Badge>
                  <span className="flex-1 text-[9px] text-agent-ink">{note.text}</span>
                  <span className="shrink-0 text-[8.5px] text-agent-faint">{relativeTime(note.added_at)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <span className="text-[9px] text-agent-faint">No notes yet.</span>
          )}

          {addingNote ? (
            <div className="flex flex-col gap-1.5">
              <input
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.target.value)}
                placeholder="Note text…"
                className="w-full rounded border border-agent-border bg-white px-2 py-1 text-[10px] text-agent-ink outline-none focus:border-violet-400"
              />
              <select
                value={noteCategory}
                onChange={(e) => setNoteCategory(e.target.value as NoteCategory)}
                className="w-full rounded border border-agent-border bg-white px-2 py-1 text-[10px] text-agent-ink outline-none focus:border-violet-400"
              >
                {NOTE_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>{cat}</option>
                ))}
              </select>
              <div className="flex gap-1">
                <button
                  type="button"
                  disabled={savingNote || !noteDraft.trim()}
                  onClick={() => void handleAddNote()}
                  className="rounded bg-agent-ink px-2 py-1 text-[9px] font-medium text-white disabled:opacity-50"
                >
                  {savingNote ? 'Adding…' : 'Add'}
                </button>
                <button
                  type="button"
                  onClick={() => { setAddingNote(false); setNoteDraft(''); setNoteCategory('general') }}
                  className="rounded border border-agent-border bg-white px-2 py-1 text-[9px] text-agent-muted hover:text-agent-ink"
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setAddingNote(true)}
                className="rounded border border-agent-border bg-white px-2 py-1 text-[9px] text-agent-muted hover:text-agent-ink"
              >
                Add note
              </button>
              {notes.length > 0 && (
                <>
                  <button
                    type="button"
                    disabled={clearingNotes}
                    onClick={() => void handleClearNotes()}
                    className={`flex items-center gap-0.5 rounded border px-2 py-1 text-[9px] font-medium transition ${
                      clearConfirm
                        ? 'border-red-400 bg-red-50 text-red-700 hover:bg-red-100'
                        : 'border-agent-border bg-white text-agent-muted hover:border-red-300 hover:text-red-600'
                    } disabled:opacity-50`}
                  >
                    <IconTrash size={10} />
                    {clearConfirm ? 'Confirm?' : 'Clear all'}
                  </button>
                  {clearConfirm && (
                    <button
                      type="button"
                      onClick={() => setClearConfirm(false)}
                      className="text-[9px] text-agent-muted underline"
                    >
                      Cancel
                    </button>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Change Log */}
      <section>
        <SectionHeader icon={<IconGitCommit size={12} />} label="Change Log" />
        <div className="flex flex-col gap-1.5 rounded-md bg-agent-soft p-2.5">
          {loading ? (
            <Skeleton />
          ) : changelog.length > 0 ? (
            <ul className="flex flex-col gap-1">
              {changelog.map((entry, i) => (
                <li key={i} className="flex items-center gap-1.5">
                  <Badge variant={entry.action === 'deleted' ? 'amber' : 'neutral'}>
                    {entry.action}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate font-mono text-[9px] text-agent-ink" title={entry.file}>
                    {entry.file.split('/').pop() ?? entry.file}
                  </span>
                  <span className="shrink-0 text-[8.5px] text-agent-faint">{relativeTime(entry.at)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <span className="text-[9px] text-agent-faint">No changes recorded yet.</span>
          )}
        </div>
      </section>
    </div>
  )
}
