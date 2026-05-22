import { useState } from 'react'
import { IconClipboard, IconCheck } from '@tabler/icons-react'

interface Props {
  onDismiss: () => void
}

interface FeatureCard {
  emoji: string
  title: string
  description: string
}

const features: FeatureCard[] = [
  {
    emoji: '🌐',
    title: 'Browser',
    description: 'Control a real Playwright browser. Screenshot, click, navigate.',
  },
  {
    emoji: '📁',
    title: 'Files',
    description: 'Read, write, and search your workspace files.',
  },
  {
    emoji: '🎭',
    title: 'Mocking',
    description: 'Intercept OpenAI/Anthropic/Stripe calls. Zero API cost with FREE_MODE.',
  },
  {
    emoji: '📋',
    title: 'Reports',
    description: 'Every session is logged. Generate an HTML report in one click.',
  },
]

const snippets = [
  'agentdesk --target-url=http://localhost:5173',
  'agentdesk --free-mode --target-url=http://localhost:5173',
]

function CodeSnippet({ code }: { code: string }) {
  const [copied, setCopied] = useState(false)

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // silently ignore
    }
  }

  return (
    <div className="relative flex items-center gap-1 rounded-md border border-agent-border bg-agent-soft">
      <pre className="min-w-0 flex-1 overflow-x-auto px-3 py-2 font-mono text-[10px] text-agent-ink">{code}</pre>
      <button
        type="button"
        onClick={() => void handleCopy()}
        title="Copy to clipboard"
        className="mr-1.5 shrink-0 rounded border border-agent-border bg-white p-1 text-agent-muted hover:text-agent-ink"
      >
        {copied ? <IconCheck size={11} className="text-green-600" /> : <IconClipboard size={11} />}
      </button>
    </div>
  )
}

export function WelcomeOverlay({ onDismiss }: Props) {
  const [dontShow, setDontShow] = useState(false)

  function handleGetStarted() {
    if (dontShow) {
      try {
        localStorage.setItem('agentdesk_welcome_seen', '1')
      } catch {
        // ignore
      }
    }
    onDismiss()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4">
      <div className="flex w-full max-w-lg flex-col gap-5 rounded-xl bg-white p-6 shadow-xl">
        {/* Header */}
        <div className="text-center">
          <h1 className="text-[18px] font-semibold tracking-[-0.03em] text-agent-ink">Welcome to AgentDesk</h1>
          <p className="mt-1 text-[12px] text-agent-muted">
            Your AI agent sandbox — browser, files, terminal, and mock APIs all in one place.
          </p>
        </div>

        {/* Feature grid */}
        <div className="grid grid-cols-2 gap-2.5">
          {features.map((f) => (
            <div
              key={f.title}
              className="flex flex-col gap-1 rounded-lg border border-agent-border bg-agent-soft p-3"
            >
              <div className="flex items-center gap-1.5">
                <span className="text-[16px] leading-none">{f.emoji}</span>
                <span className="text-[11px] font-medium text-agent-ink">{f.title}</span>
              </div>
              <p className="text-[10px] leading-[1.4] text-agent-muted">{f.description}</p>
            </div>
          ))}
        </div>

        {/* Quick-start snippets */}
        <div className="flex flex-col gap-1.5">
          <div className="text-[9px] font-medium uppercase tracking-[0.07em] text-agent-faint">Quick start</div>
          {snippets.map((s) => (
            <CodeSnippet key={s} code={s} />
          ))}
        </div>

        {/* CTA */}
        <div className="flex flex-col items-center gap-2.5">
          <button
            type="button"
            onClick={handleGetStarted}
            className="w-full rounded-lg bg-green-600 px-4 py-2.5 text-[13px] font-medium text-white transition hover:bg-green-700 active:scale-[0.98]"
          >
            Get Started
          </button>
          <label className="flex cursor-pointer items-center gap-1.5 text-[10px] text-agent-muted">
            <input
              type="checkbox"
              checked={dontShow}
              onChange={(e) => setDontShow(e.target.checked)}
              className="h-3 w-3 accent-green-600"
            />
            Don't show again
          </label>
        </div>
      </div>
    </div>
  )
}
