import { AttachAddon } from '@xterm/addon-attach'
import { FitAddon } from '@xterm/addon-fit'
import { WebLinksAddon } from '@xterm/addon-web-links'
import { Terminal as XTerm } from '@xterm/xterm'
import { useEffect, useMemo, useRef, useState } from 'react'
import '@xterm/xterm/css/xterm.css'
import { WS_BASE_URL } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

interface TerminalProps {
  websocketEnabled?: boolean
}

const XTERM_THEME = {
  background: '#ffffff',
  foreground: '#1a1a18',
  cursor: '#7c3aed',
  selectionBackground: '#ede9fe',
  black: '#1a1a18',
  brightBlack: '#6b6b68',
  green: '#15803d',
  brightGreen: '#16a34a',
  red: '#dc2626',
  brightRed: '#ef4444',
  yellow: '#d97706',
  blue: '#0369a1',
  cyan: '#0891b2',
  magenta: '#7c3aed',
  white: '#f5f4f0',
  brightWhite: '#ffffff',
}

export function Terminal({ websocketEnabled = false }: TerminalProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const sessionId = useSandboxStore((s) => s.sessionId)
  const [usePty, setUsePty] = useState(false)

  const terminalUrl = useMemo(() => {
    if (!sessionId) return null
    return usePty
      ? `${WS_BASE_URL}/ws/pty/${sessionId}`
      : `${WS_BASE_URL}/ws/terminal/${sessionId}`
  }, [sessionId, usePty])

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const terminal = new XTerm({
      theme: XTERM_THEME,
      fontFamily: "'SF Mono', 'Fira Code', Consolas, monospace",
      fontSize: 10,
      lineHeight: 1.5,
      cursorBlink: true,
      cursorStyle: 'block',
      disableStdin: !websocketEnabled,
    })

    const fitAddon = new FitAddon()
    terminal.loadAddon(fitAddon)
    terminal.loadAddon(new WebLinksAddon())
    terminal.open(container)
    fitAddon.fit()

    let socket: WebSocket | null = null

    if (websocketEnabled && terminalUrl) {
      socket = new WebSocket(terminalUrl)

      if (usePty) {
        // PTY mode: binary data, send resize events
        socket.binaryType = 'arraybuffer'

        socket.addEventListener('open', () => {
          // Send initial size
          const { cols, rows } = terminal
          socket!.send(new TextEncoder().encode(`\x1b[8;${rows};${cols}t`))
        })

        socket.addEventListener('message', (e) => {
          const data = e.data instanceof ArrayBuffer
            ? new TextDecoder().decode(e.data)
            : (e.data as string)
          terminal.write(data)
        })

        terminal.onData((data) => socket?.send(new TextEncoder().encode(data)))

        terminal.onResize(({ cols, rows }) => {
          socket?.send(new TextEncoder().encode(`\x1b[8;${rows};${cols}t`))
        })
      } else {
        terminal.loadAddon(new AttachAddon(socket))
        terminal.writeln('\x1b[90mConnecting to sandbox terminal...\x1b[0m')
      }
    } else {
      terminal.writeln('\x1b[90mWaiting for backend session...\x1b[0m')
    }

    const resizeObserver = new ResizeObserver(() => fitAddon.fit())
    resizeObserver.observe(container)

    return () => {
      resizeObserver.disconnect()
      socket?.close()
      terminal.dispose()
    }
  }, [terminalUrl, websocketEnabled, usePty])

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex justify-end border-b border-agent-border px-2 py-0.5">
        <button
          type="button"
          onClick={() => setUsePty((v) => !v)}
          className={`text-[9px] rounded px-1.5 py-px ${usePty ? 'bg-violet-100 text-violet-700' : 'bg-agent-soft text-agent-muted'}`}
          title={usePty ? 'Switch to basic terminal' : 'Switch to PTY (interactive mode)'}
        >
          {usePty ? 'PTY' : 'basic'}
        </button>
      </div>
      <div ref={containerRef} className="flex-1 overflow-hidden bg-white px-2 py-2" />
    </div>
  )
}
