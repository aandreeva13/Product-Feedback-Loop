import { Button, Stack, Typography } from '@mui/material'
import { useMemo } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { AppShell } from '../components/AppShell'
import { ProcessingPanel } from '../sections/ProcessingPanel'

export function RunProcessingPage() {
  const navigate = useNavigate()
  const { runId } = useParams()
  const resolvedRunId = useMemo(() => Number(runId), [runId])

  const backToAnalyze = () => {
    // Clear optional history state only; URL remains source of truth.
    try {
      window.localStorage.removeItem('pfl:lastRunId')
    } catch {
      // ignore
    }
    navigate('/')
  }

  if (!Number.isFinite(resolvedRunId) || resolvedRunId <= 0) {
    return (
      <AppShell>
        <Stack spacing={2}>
          <Typography variant="h6">Invalid run id.</Typography>
          <Button variant="outlined" onClick={backToAnalyze}>
            Back to Analyze
          </Button>
        </Stack>
      </AppShell>
    )
  }

  return (
    <AppShell>
      <Stack spacing={2}>
        <Stack direction="row" justifyContent="space-between" alignItems="center">
          <Typography variant="h4">Processing</Typography>
          <Button variant="outlined" onClick={backToAnalyze}>
            Back to Analyze
          </Button>
        </Stack>
        <ProcessingPanel runId={resolvedRunId} />
      </Stack>
    </AppShell>
  )
}
