import type { BrowserPreviewState, FileNode } from '../store/sandbox'

export const API_BASE_URL = import.meta.env.VITE_AGENTDESK_API_URL || window.location.origin
export const WS_BASE_URL = API_BASE_URL.replace(/^http/, 'ws')

interface SandboxResponse {
  id: string
  project_dir: string
  target_url: string
  status: 'idle' | 'running' | 'waiting_approval' | 'error'
  mocking_enabled: boolean
}

interface FileTreeResponse {
  files: FileNode[]
}

interface ReadFileResponse {
  success: boolean
  path: string
  content: string
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...init?.headers,
    },
  })

  if (!response.ok) {
    const detail = await response.text()
    throw new Error(detail || `AgentDesk API request failed: ${response.status}`)
  }

  return response.json() as Promise<T>
}

export interface CostStats {
  total_cost_usd: number
  total_calls: number
  total_input_tokens: number
  total_output_tokens: number
  by_provider: Record<string, { calls: number; cost_usd: number; input_tokens: number; output_tokens: number }>
  recent: Array<{ provider: string; model: string; input_tokens: number; output_tokens: number; cost_usd: number; timestamp: number }>
}

export interface SearchResult {
  path: string
  line: number
  column: number
  content: string
  match_start: number
  match_end: number
}

export interface Template {
  id: string
  name: string
  description: string
  tags: string[]
  icon: string
}

export interface NetworkRequest {
  method: string
  url: string
  status: number | null
  request_size: number
  response_size: number
  duration_ms: number
  timestamp: number
}

export interface MockingScenarioState {
  enabled: boolean
  scenario: string
  available_scenarios: Record<string, string>
  call_counts: Record<string, number>
  domains: Record<string, string>
}

export interface MemoryEntry {
  value: unknown
  set_at: number
  ttl_remaining: number | null
}

export interface SessionReport {
  session_id: string
  has_html: boolean
  has_json: boolean
  started_at: string
  report_url: string
}

export interface CassetteStats {
  total: number
  by_service: Record<string, number>
  cassettes_dir: string
}

export interface CassetteEntry {
  cassette_id: string
  service: string
  method: string
  url: string
  play_count: number
  recorded_at: string
}

export const agentdeskApi = {
  getSandbox: () => request<SandboxResponse>('/v1/sandbox'),
  getFileTree: () => request<FileTreeResponse>('/v1/files/tree?max_depth=12'),
  readFile: (path: string) =>
    request<ReadFileResponse>('/v1/files/read', { method: 'POST', body: JSON.stringify({ path }) }),
  writeFile: (path: string, content: string) =>
    request<{ success: boolean; path: string; bytes: number }>('/v1/files/write', {
      method: 'POST',
      body: JSON.stringify({ path, content }),
    }),
  requestScreenshot: (url: string) =>
    request<BrowserPreviewState>('/v1/browser/screenshot', { method: 'POST', body: JSON.stringify({ url }) }),
  browserAction: (payload: {
    url: string
    action: 'screenshot' | 'navigate' | 'click' | 'click_xy' | 'type' | 'scroll' | 'hover' | 'keypress' | 'select' | 'wait' | 'reload'
    selector?: string; text?: string; key?: string; value?: string
    x?: number; y?: number; scroll_y?: number; timeout_ms?: number; full_page?: boolean
  }) => request<BrowserPreviewState>('/v1/browser/action', { method: 'POST', body: JSON.stringify(payload) }),
  setMocking: (enabled: boolean) =>
    request<{ enabled: boolean }>('/v1/mocking', { method: 'POST', body: JSON.stringify({ enabled }) }),
  respondGuardrail: (allow: boolean) =>
    request<{ allow: boolean }>('/v1/guardrails/respond', { method: 'POST', body: JSON.stringify({ allow }) }),

  // Cost Tracker
  getCosts: () => request<CostStats>('/v1/costs'),
  resetCosts: () => request<{ ok: boolean }>('/v1/costs/reset', { method: 'POST' }),

  // Recording
  startRecording: () => request<{ active: boolean; frame_count: number }>('/v1/recording/start', { method: 'POST' }),
  stopRecording: () => request<{ active: boolean; frame_count: number }>('/v1/recording/stop', { method: 'POST' }),
  getRecordingStatus: () => request<{ active: boolean; frame_count: number; duration_s: number }>('/v1/recording/status'),
  exportGifUrl: () => `${API_BASE_URL}/v1/recording/export.gif`,

  // Search
  searchFiles: (query: string, opts?: { regex?: boolean; case_sensitive?: boolean }) =>
    request<{ results: SearchResult[]; query: string }>('/v1/files/search', {
      method: 'POST',
      body: JSON.stringify({ query, ...opts }),
    }),

  // Snapshots diff
  getSnapshotDiff: (snapshotId: string) =>
    request<{ snapshot_id: string; files: Array<{ path: string; before: string; after: string }> }>(
      `/v1/snapshots/${snapshotId}/diff`,
    ),

  // Templates
  getTemplates: () => request<{ templates: Template[] }>('/v1/templates'),
  applyTemplate: (id: string) => request<{ ok: boolean; files_written: string[] }>(`/v1/templates/${id}/apply`, { method: 'POST' }),

  // Snapshots
  rollbackSnapshot: (snapshotId: string) =>
    request<{ success: boolean }>(`/v1/snapshots/${snapshotId}/rollback`, { method: 'POST' }),

  // Network Inspector
  getNetworkRequests: () => request<{ requests: NetworkRequest[] }>('/v1/network/requests'),
  clearNetworkRequests: () => request<{ ok: boolean }>('/v1/network/clear', { method: 'POST' }),

  // Mocking scenario
  getMockingScenario: () => request<MockingScenarioState>('/v1/mocking/scenario'),
  setMockingScenario: (scenario: string) =>
    request<{ scenario: string; enabled: boolean }>('/v1/mocking/scenario', {
      method: 'POST', body: JSON.stringify({ scenario }),
    }),

  // Memory
  getMemory: (prefix = '') => request<{ memory: Record<string, MemoryEntry> }>(`/v1/memory?prefix=${encodeURIComponent(prefix)}`),
  setMemoryKey: (key: string, value: unknown, ttl?: number) =>
    request<{ key: string; set: boolean }>(`/v1/memory/${encodeURIComponent(key)}`, {
      method: 'PUT', body: JSON.stringify({ value, ttl }),
    }),
  deleteMemoryKey: (key: string) =>
    request<{ deleted: boolean }>(`/v1/memory/${encodeURIComponent(key)}`, { method: 'DELETE' }),

  // Reports
  getReports: () => request<{ reports: SessionReport[] }>('/v1/reports'),
  getReportHtmlUrl: (sessionId: string) => `${API_BASE_URL}/v1/reports/${sessionId}/html`,
  generateReport: (sessionId: string) =>
    request<{ session_id: string; summary: unknown; report_url: string }>(`/v1/reports/${sessionId}/generate`, { method: 'POST' }),

  // Cassettes
  getCassetteStats: () => request<CassetteStats>('/v1/cassettes/stats'),
  getCassettes: (service?: string) =>
    request<{ cassettes: CassetteEntry[] }>(`/v1/cassettes${service ? `?service=${encodeURIComponent(service)}` : ''}`),
  deleteCassette: (cassetteId: string) =>
    request<{ deleted: boolean }>(`/v1/cassettes/${encodeURIComponent(cassetteId)}`, { method: 'DELETE' }),

  // Dev server detection
  getDevServer: () => request<{ detected: boolean; primary: { port: number; url: string; framework: string | null; title: string | null } | null; all: Array<{ port: number; url: string; framework: string | null; title: string | null }> }>('/v1/devserver'),
  scanDevServers: () => fetch(`${API_BASE_URL}/v1/devserver/scan`, { method: 'POST' }).then(r => r.json()),

  // Project context
  getProjectContext: (reindex = false) => request<{
    codebase: { framework?: string; stack: string[]; entry_points: string[]; top_level: string[]; git?: { branch?: string; recent_commits: string[] } } | null;
    goal: { text: string; context: string; set_at: string } | null;
    notes: Array<{ text: string; category: string; added_at: string }>;
    changelog: Array<{ file: string; action: string; at: string }>;
  }>(`/v1/context${reindex ? '?reindex=true' : ''}`),
  setProjectGoal: (goal: string, context = '') => fetch(`${API_BASE_URL}/v1/context/goal`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ goal, context }),
  }).then(r => r.json()),
  addProjectNote: (note: string, category = 'general') => fetch(`${API_BASE_URL}/v1/context/notes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ note, category }),
  }).then(r => r.json()),
  clearProjectNotes: () => fetch(`${API_BASE_URL}/v1/context/notes`, { method: 'DELETE' }).then(r => r.json()),
  getChangelog: (limit = 20) => request<{ changelog: Array<{ file: string; action: string; at: string }> }>(`/v1/context/changelog?limit=${limit}`),
}
