import { useEffect, useState } from 'react'

import { RunProgressPanel } from './RunProgressPanel'

export function ProcessingPanel() {
  const [runId, setRunId] = useState<number | null>(null)

  useEffect(() => {
    const raw = localStorage.getItem('pfl:lastRunId')
    if (raw) setRunId(Number(raw))

    function onStorage(e: StorageEvent) {
      if (e.key === 'pfl:lastRunId') {
        const next = e.newValue
        setRunId(next ? Number(next) : null)
      }
    }

    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  return <RunProgressPanel runId={runId} />
}
