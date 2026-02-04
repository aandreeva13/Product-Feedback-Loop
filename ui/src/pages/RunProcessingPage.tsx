import { Typography } from '@mui/material'
import { useMemo } from 'react'
import { useParams } from 'react-router-dom'

import { AppShell } from '../components/AppShell'
import { ProcessingPanel } from '../sections/ProcessingPanel'

export function RunProcessingPage() {
  const { runId } = useParams()
  const resolvedRunId = useMemo(() => Number(runId), [runId])

  if (!Number.isFinite(resolvedRunId) || resolvedRunId <= 0) {
    return (
      <AppShell>
        <Typography variant="h6">Invalid run id.</Typography>
      </AppShell>
    )
  }

  return (
    <AppShell>
      <ProcessingPanel runId={resolvedRunId} />
    </AppShell>
  )
}
