import { useEffect, useState } from 'react'
import { GuardrailModal } from './components/GuardrailModal'
import { MainLayout } from './components/MainLayout'
import { SearchPanel } from './components/SearchPanel'
import { StatusBar } from './components/StatusBar'
import { TopBar } from './components/TopBar'
import { WelcomeOverlay } from './components/WelcomeOverlay'
import { useSandboxWS } from './hooks/useSandboxWS'

function App() {
  useSandboxWS({ enabled: true })
  const [searchOpen, setSearchOpen] = useState(false)
  const [showWelcome, setShowWelcome] = useState(() => {
    try { return !localStorage.getItem('agentdesk_welcome_seen') }
    catch { return false }
  })

  function dismissWelcome() {
    try { localStorage.setItem('agentdesk_welcome_seen', '1') } catch {}
    setShowWelcome(false)
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'F') {
        e.preventDefault()
        setSearchOpen((v) => !v)
      }
      if (e.key === 'Escape') setSearchOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="h-screen w-screen overflow-hidden bg-[#f8f8f7] text-agent-ink">
      <div className="relative flex h-full w-full flex-col overflow-hidden border border-agent-border bg-white text-xs shadow-sm">
        <TopBar onSearchOpen={() => setSearchOpen(true)} />
        <div className="relative min-h-0 flex-1 overflow-hidden">
          <MainLayout />
          {searchOpen && (
            <div className="absolute inset-y-0 left-0 z-30 w-80 border-r border-agent-border shadow-xl">
              <SearchPanel onClose={() => setSearchOpen(false)} />
            </div>
          )}
        </div>
        <GuardrailModal />
        <StatusBar />
        {showWelcome && <WelcomeOverlay onDismiss={dismissWelcome} />}
      </div>
    </div>
  )
}

export default App
