import { IconEye } from '@tabler/icons-react'
import { useMemo, useState, useEffect } from 'react'
import { agentdeskApi, API_BASE_URL } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

function screenshotSrc(screenshot: string | null) {
  if (!screenshot) return null
  return screenshot.startsWith('data:') ? screenshot : `data:image/png;base64,${screenshot}`
}

type BrowserAction = 'screenshot' | 'navigate' | 'click' | 'click_xy' | 'type' | 'scroll' | 'hover' | 'keypress' | 'select' | 'wait' | 'reload'

export function BrowserPreview() {
  const preview = useSandboxStore((state) => state.preview)
  const updatePreview = useSandboxStore((state) => state.updatePreview)
  const [isCapturing, setIsCapturing] = useState(false)
  const [urlDraft, setUrlDraft] = useState<string | null>(null)
  const [selector, setSelector] = useState('')
  const [text, setText] = useState('')
  const [key, setKey] = useState('Enter')
  const [actionError, setActionError] = useState<string | null>(null)
  const [scanning, setScanning] = useState(false)
  const [detectedServer, setDetectedServer] = useState<{ url: string; framework: string | null; title: string | null; port?: number } | null>(null)
  const url = urlDraft ?? preview.url
  const src = useMemo(() => screenshotSrc(preview.screenshot), [preview.screenshot])
  const updatedLabel = preview.updatedAt ? `${new Date(preview.updatedAt).toLocaleTimeString()} screenshot` : 'no screenshot captured'

  const runBrowserAction = async (action: BrowserAction, overrideUrl?: string) => {
    setIsCapturing(true)
    setActionError(null)
    const targetUrl = overrideUrl ?? url
    try {
      const nextPreview =
        action === 'screenshot'
          ? await agentdeskApi.requestScreenshot(targetUrl)
          : await agentdeskApi.browserAction({
              url: targetUrl,
              action,
              selector: selector || undefined,
              text: text || undefined,
              key: key || undefined,
              value: text || undefined,
              scroll_y: 600,
              timeout_ms: 10_000,
            })
      updatePreview(nextPreview)
      setUrlDraft(nextPreview.url)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Browser action failed')
      updatePreview({ status: 'stale' })
    } finally {
      setIsCapturing(false)
    }
  }

  useEffect(() => {
    if (url) return  // already have a URL
    setScanning(true)
    const interval = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/v1/devserver`)
        if (!res.ok) return
        const data = await res.json()
        if (data.detected && data.primary?.url) {
          clearInterval(interval)
          setScanning(false)
          setDetectedServer(data.primary)
          setUrlDraft(data.primary.url)
          // Auto-navigate with the detected URL (pass explicitly to avoid stale closure)
          void runBrowserAction('navigate', data.primary.url)
        }
      } catch { /* ignore */ }
    }, 3000)
    return () => { clearInterval(interval); setScanning(false) }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url])

  const handleScan = async () => {
    try {
      await agentdeskApi.scanDevServers()
    } catch { /* ignore */ }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-col gap-1 border-b border-agent-border p-2">
        <div className="flex items-center justify-between text-[9px] uppercase tracking-[0.18em] text-agent-faint">
          <span>Target app</span>
          <span>{url ? 'connected' : 'not configured'}</span>
        </div>
        <div className="flex gap-1">
          <input
            value={url}
            onChange={(event) => setUrlDraft(event.target.value)}
            className={`min-w-0 flex-1 rounded border border-agent-border px-2 py-1 font-mono text-[10px] outline-none focus:border-violet-400 ${scanning ? 'animate-pulse placeholder:text-agent-faint' : ''}`}
            placeholder={scanning ? '🔍 Scanning for dev servers...' : 'Set target app URL, e.g. http://localhost:5173'}
          />
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing} onClick={() => void runBrowserAction('navigate')}>
            Go
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing} onClick={() => void handleScan()}>
            Scan
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing} onClick={() => void runBrowserAction('screenshot')}>
            Shot
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing} onClick={() => void runBrowserAction('scroll')}>
            Scroll
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing} onClick={() => void runBrowserAction('reload')}>
            Reload
          </button>
        </div>
        {detectedServer && (
          <div className="flex items-center gap-1 text-[9px] text-green-600">
            <span className="rounded border border-green-200 bg-green-50 px-1.5 py-0.5 font-medium">
              ✓ Auto-detected: {detectedServer.framework ?? 'dev server'}{detectedServer.port ? ` on port ${detectedServer.port}` : ''}
            </span>
          </div>
        )}
        <div className="flex gap-1">
          <input
            value={selector}
            onChange={(event) => setSelector(event.target.value)}
            className="min-w-0 flex-1 rounded border border-agent-border px-2 py-1 font-mono text-[10px] outline-none focus:border-violet-400"
            placeholder="CSS selector"
          />
          <input
            value={text}
            onChange={(event) => setText(event.target.value)}
            className="min-w-0 flex-1 rounded border border-agent-border px-2 py-1 font-mono text-[10px] outline-none focus:border-violet-400"
            placeholder="Text / select value"
          />
          <input
            value={key}
            onChange={(event) => setKey(event.target.value)}
            className="w-20 rounded border border-agent-border px-2 py-1 font-mono text-[10px] outline-none focus:border-violet-400"
            placeholder="Key"
          />
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing || !selector} onClick={() => void runBrowserAction('click')}>
            Click
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing || !selector} onClick={() => void runBrowserAction('hover')}>
            Hover
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing || !selector} onClick={() => void runBrowserAction('type')}>
            Type
          </button>
          <button type="button" className="agent-button text-agent-ink" disabled={isCapturing || !key} onClick={() => void runBrowserAction('keypress')}>
            Key
          </button>
        </div>
      </div>
      <div className="relative min-h-0 flex-1 overflow-hidden border-b border-agent-border bg-slate-50">
        {src ? (
          <img src={src} alt="Live browser preview" className="h-full w-full object-contain" />
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-2 px-4 text-center text-[10px] text-agent-muted">
            <IconEye size={18} className="text-agent-faint" />
            Browser preview is waiting for a backend screenshot.
            <button type="button" className="agent-button text-agent-ink" disabled={isCapturing} onClick={() => void runBrowserAction('screenshot')}>
              {isCapturing ? 'Capturing...' : 'Capture screenshot'}
            </button>
          </div>
        )}
        <div className="absolute bottom-2 right-2 flex items-center gap-1 rounded border border-violet-200 bg-violet-50 px-2 py-0.5 text-[9px] text-violet-700">
          <IconEye size={10} />
          agent vision {preview.status === 'live' ? 'on' : 'ready'}
        </div>
      </div>
      <div className="flex shrink-0 items-center justify-between border-t border-agent-border px-2.5 py-1.5">
        <span className="truncate text-[9px] text-agent-faint">Playwright. {preview.title || updatedLabel}</span>
        <button type="button" className={preview.status === 'live' ? 'text-[9px] text-green-500' : 'text-[9px] text-agent-faint'} onClick={() => void runBrowserAction('screenshot')}>
          {isCapturing ? 'capturing' : preview.status}
        </button>
      </div>
      {(preview.console_errors?.length || preview.network_blocked?.length) && (
        <div className="max-h-16 overflow-auto border-t border-agent-border px-2 py-1 text-[9px] text-red-600">
          {[...(preview.console_errors ?? []), ...(preview.network_blocked ?? [])].slice(-4).map((item) => (
            <div key={item} className="truncate">
              {item}
            </div>
          ))}
        </div>
      )}
      {actionError && <div className="border-t border-agent-border px-2 py-1 text-[9px] text-red-600">{actionError}</div>}
    </div>
  )
}
