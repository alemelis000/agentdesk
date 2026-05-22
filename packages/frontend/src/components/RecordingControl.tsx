import { IconPlayerRecord, IconPlayerStop, IconDownload } from '@tabler/icons-react'
import { useState } from 'react'
import { agentdeskApi } from '../lib/api'
import { useSandboxStore } from '../store/sandbox'

export function RecordingControl() {
  const recording = useSandboxStore((s) => s.recording)
  const updateRecording = useSandboxStore((s) => s.updateRecording)
  const [busy, setBusy] = useState(false)

  async function toggle() {
    setBusy(true)
    try {
      if (recording.active) {
        const s = await agentdeskApi.stopRecording()
        updateRecording({ active: s.active, frameCount: s.frame_count })
      } else {
        const s = await agentdeskApi.startRecording()
        updateRecording({ active: s.active, frameCount: 0, durationS: 0 })
      }
    } finally {
      setBusy(false)
    }
  }

  function download() {
    const a = document.createElement('a')
    a.href = agentdeskApi.exportGifUrl()
    a.download = 'agentdesk-session.gif'
    a.click()
  }

  return (
    <div className="flex items-center gap-1">
      {!recording.active && recording.frameCount > 0 && (
        <button
          type="button"
          onClick={download}
          className="agent-button border-green-300 text-green-700"
          title="Download session GIF"
        >
          <IconDownload size={13} />
          {recording.frameCount}f
        </button>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => void toggle()}
        className={recording.active ? 'agent-button border-red-300 text-red-600' : 'agent-button border-agent-border text-agent-muted'}
        title={recording.active ? 'Stop recording' : 'Record session as GIF'}
      >
        {recording.active ? <IconPlayerStop size={13} /> : <IconPlayerRecord size={13} />}
        {recording.active ? `rec ${recording.durationS}s` : 'rec'}
      </button>
    </div>
  )
}
