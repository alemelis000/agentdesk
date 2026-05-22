import { create } from 'zustand'
import { agentdeskApi, type CostStats } from '../lib/api'

export type SandboxStatus = 'idle' | 'running' | 'waiting_approval' | 'error'

export interface FileNode {
  name: string
  path: string
  type: 'file' | 'folder'
  children?: FileNode[]
  locked?: boolean
}

export interface OpenFile {
  path: string
  name: string
  language: string
  content: string
  isDirty?: boolean
  isSaving?: boolean
  error?: string | null
}

export interface Snapshot {
  id: string
  label: string
  timestamp: string
  state: 'done' | 'now' | 'future'
  hash?: string
}

export interface GuardrailEvent {
  id: string
  command: string
  reason: string
}

export interface SandboxResources {
  cpu: number
  ramMb: number
  credits?: number
}

export interface BrowserPreviewState {
  url: string
  screenshot: string | null
  updatedAt: string | null
  status: 'waiting' | 'live' | 'stale'
  title?: string
  dom_summary?: string
  console_errors?: string[]
  network_blocked?: string[]
}

interface RecordingState {
  active: boolean
  frameCount: number
  durationS: number
}

interface SandboxState {
  sessionId: string | null
  projectName: string
  status: SandboxStatus
  files: FileNode[]
  openFiles: OpenFile[]
  activeFile: string | null
  snapshots: Snapshot[]
  mockingEnabled: boolean
  guardrailPending: GuardrailEvent | null
  resources: SandboxResources
  preview: BrowserPreviewState
  fileLoadingPath: string | null
  connectionError: string | null
  costs: CostStats | null
  recording: RecordingState
  comparisonMode: boolean
  setSession: (sessionId: string, projectName?: string) => void
  setStatus: (status: SandboxStatus) => void
  setFiles: (files: FileNode[]) => void
  refreshFiles: () => Promise<void>
  openFile: (path: string) => Promise<void>
  setActiveFile: (path: string) => void
  setFileContent: (path: string, content: string, markDirty?: boolean) => void
  saveFile: (path: string) => Promise<void>
  closeFile: (path: string, options?: { discard?: boolean }) => Promise<void>
  addSnapshot: (snapshot: Snapshot) => void
  selectSnapshot: (id: string) => void
  setGuardrailPending: (event: GuardrailEvent | null) => void
  setMocking: (enabled: boolean, syncBackend?: boolean) => Promise<void>
  mockingScenario: string
  mockingCallCounts: Record<string, number>
  setMockingScenario: (scenario: string) => Promise<void>
  updateResources: (resources: SandboxResources) => void
  updatePreview: (preview: Partial<BrowserPreviewState>) => void
  updateCosts: (costs: CostStats) => void
  updateRecording: (state: Partial<RecordingState>) => void
  setComparisonMode: (enabled: boolean) => void
}

const LANGUAGE_MAP: Record<string, string> = {
  js: 'javascript',
  jsx: 'javascript',
  mjs: 'javascript',
  cjs: 'javascript',
  ts: 'typescript',
  tsx: 'typescript',
  mts: 'typescript',
  py: 'python',
  json: 'json',
  jsonc: 'json',
  md: 'markdown',
  mdx: 'markdown',
  css: 'css',
  scss: 'scss',
  less: 'less',
  html: 'html',
  htm: 'html',
  xml: 'xml',
  svg: 'xml',
  yaml: 'yaml',
  yml: 'yaml',
  toml: 'ini',
  sh: 'shell',
  bash: 'shell',
  zsh: 'shell',
  fish: 'shell',
  env: 'shell',
  rs: 'rust',
  go: 'go',
  java: 'java',
  kt: 'kotlin',
  rb: 'ruby',
  php: 'php',
  sql: 'sql',
  graphql: 'graphql',
  gql: 'graphql',
  dockerfile: 'dockerfile',
  tf: 'hcl',
  hcl: 'hcl',
  c: 'c',
  cpp: 'cpp',
  h: 'c',
  hpp: 'cpp',
  cs: 'csharp',
  swift: 'swift',
  r: 'r',
  lua: 'lua',
  txt: 'plaintext',
}

const languageByName = (name: string): string => {
  const lower = name.toLowerCase()
  const ext = lower.split('.').pop() ?? ''
  if (lower === 'dockerfile') return 'dockerfile'
  return LANGUAGE_MAP[ext] ?? 'plaintext'
}

const fileNameFromPath = (path: string) => path.split('/').at(-1) ?? path

export const useSandboxStore = create<SandboxState>((set, get) => ({
  sessionId: null,
  projectName: 'workspace',
  status: 'idle',
  files: [],
  openFiles: [],
  activeFile: null,
  snapshots: [],
  mockingEnabled: false,
  mockingScenario: 'success',
  mockingCallCounts: {},
  guardrailPending: null,
  resources: { cpu: 0, ramMb: 0 },
  preview: {
    url: import.meta.env.VITE_AGENTDESK_TARGET_URL ?? '',
    screenshot: null,
    updatedAt: null,
    status: 'waiting',
  },
  fileLoadingPath: null,
  connectionError: null,
  costs: null,
  recording: { active: false, frameCount: 0, durationS: 0 },
  comparisonMode: false,
  setSession: (sessionId, projectName) => set({ sessionId, projectName: projectName ?? get().projectName }),
  setStatus: (status) => set({ status }),
  setFiles: (files) => set({ files }),
  refreshFiles: async () => {
    set({ connectionError: null })
    try {
      const response = await agentdeskApi.getFileTree()
      set({ files: response.files })
    } catch (error) {
      set({ connectionError: error instanceof Error ? error.message : 'Unable to refresh workspace' })
    }
  },
  openFile: async (path) => {
    const name = fileNameFromPath(path)
    const existing = get().openFiles.find((file) => file.path === path)

    if (existing) {
      set({ activeFile: path })
      return
    }

    set({ activeFile: path, fileLoadingPath: path, connectionError: null })

    try {
      const response = await agentdeskApi.readFile(path)
      set((state) => ({
        fileLoadingPath: null,
        openFiles: [
          ...state.openFiles,
          {
            path,
            name,
            language: languageByName(name),
            content: response.content,
            isDirty: false,
            isSaving: false,
            error: null,
          },
        ],
      }))
    } catch (error) {
      set({ fileLoadingPath: null, connectionError: error instanceof Error ? error.message : 'Unable to open file' })
    }
  },
  setActiveFile: (path) => set({ activeFile: path }),
  setFileContent: (path, content, markDirty = true) =>
    set((state) => ({
      openFiles: state.openFiles.map((file) =>
        file.path === path ? { ...file, content, isDirty: markDirty ? true : file.isDirty, error: null } : file,
      ),
    })),
  saveFile: async (path) => {
    const file = get().openFiles.find((openFile) => openFile.path === path)
    if (!file || !file.isDirty) return

    set((state) => ({
      openFiles: state.openFiles.map((openFile) => (openFile.path === path ? { ...openFile, isSaving: true } : openFile)),
    }))

    try {
      await agentdeskApi.writeFile(path, file.content)
      set((state) => ({
        openFiles: state.openFiles.map((openFile) =>
          openFile.path === path ? { ...openFile, isDirty: false, isSaving: false, error: null } : openFile,
        ),
      }))
    } catch (error) {
      set((state) => ({
        openFiles: state.openFiles.map((openFile) =>
          openFile.path === path
            ? { ...openFile, isSaving: false, error: error instanceof Error ? error.message : 'Unable to save file' }
            : openFile,
        ),
      }))
    }
  },
  closeFile: async (path, options) => {
    const file = get().openFiles.find((openFile) => openFile.path === path)
    if (file?.isDirty && !options?.discard) {
      await get().saveFile(path)
      const savedFile = get().openFiles.find((openFile) => openFile.path === path)
      if (savedFile?.isDirty || savedFile?.error) return
    }

    set((state) => {
      const closingIndex = state.openFiles.findIndex((openFile) => openFile.path === path)
      const nextOpenFiles = state.openFiles.filter((openFile) => openFile.path !== path)
      const nextActiveFile =
        state.activeFile === path ? (nextOpenFiles[Math.max(0, closingIndex - 1)] ?? nextOpenFiles[0])?.path ?? null : state.activeFile

      return {
        openFiles: nextOpenFiles,
        activeFile: nextActiveFile,
      }
    })
  },
  addSnapshot: (snapshot) =>
    set((state) => ({
      snapshots: [...state.snapshots, snapshot],
    })),
  selectSnapshot: (id) =>
    set((state) => ({
      snapshots: state.snapshots.map((snapshot) => {
        if (snapshot.state === 'future') return snapshot
        return { ...snapshot, state: snapshot.id === id ? 'now' : 'done' }
      }),
    })),
  setGuardrailPending: (event) => set({ guardrailPending: event, status: event ? 'waiting_approval' : 'running' }),
  setMocking: async (enabled, syncBackend = false) => {
    set({ mockingEnabled: enabled })
    if (!syncBackend) return

    try {
      await agentdeskApi.setMocking(enabled)
    } catch (error) {
      set({ mockingEnabled: !enabled, connectionError: error instanceof Error ? error.message : 'Unable to toggle mocking' })
    }
  },
  setMockingScenario: async (scenario) => {
    try {
      const result = await agentdeskApi.setMockingScenario(scenario)
      set({ mockingScenario: result.scenario, mockingEnabled: result.enabled })
    } catch (error) {
      set({ connectionError: error instanceof Error ? error.message : 'Unable to set scenario' })
    }
  },
  updateResources: (resources) => set({ resources }),
  updatePreview: (preview) => set((state) => ({ preview: { ...state.preview, ...preview } })),
  updateCosts: (costs) => set({ costs }),
  updateRecording: (rec) => set((state) => ({ recording: { ...state.recording, ...rec } })),
  setComparisonMode: (enabled) => set({ comparisonMode: enabled }),
}))
