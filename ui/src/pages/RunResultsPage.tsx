import { useMemo } from 'react'
import { Link as RouterLink, useNavigate, useParams } from 'react-router-dom'
import { Button, Stack, Typography } from '@mui/material'

import { AppShell } from '../components/AppShell'

import { ResultsDashboard } from '../sections/ResultsDashboard'
import { FeatureRequestsAndJira } from '../sections/FeatureRequestsAndJira'

export function RunResultsPage() {
  const navigate = useNavigate()
  const { runId } = useParams()
  const resolvedRunId = useMemo(() => Number(runId), [runId])

  const onViewFullReport = () => {
    navigate(`/runs/${resolvedRunId}/report`)
  }

  const backToAnalyze = () => {
    try {
      window.localStorage.removeItem('pfl:lastRunId')
    } catch {
      // ignore
    }
    navigate('/')
  }

  if (!Number.isFinite(resolvedRunId)) {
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
      <Stack spacing={1} sx={{ mb: 2 }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center">
          <Typography variant="h4">Results</Typography>
          <Button variant="outlined" onClick={backToAnalyze}>
            Back to Analyze
          </Button>
        </Stack>
        <Typography variant="body2" color="text.secondary">
          Run ID: <b>{resolvedRunId}</b>
        </Typography>
      </Stack>

      {/* Single page layout (matches Screen 3 mock): overview + features/tickets/notification */}
      <Stack spacing={3}>
        <ResultsDashboard runId={resolvedRunId} />
        <FeatureRequestsAndJira runId={resolvedRunId} />

        {/* Bottom action row (as in mock) */}
        <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} justifyContent="flex-end">
          <Button component={RouterLink} to="/" variant="outlined">
            Analyze More
          </Button>
          <Button variant="contained" onClick={onViewFullReport}>
            View Full Report
          </Button>
        </Stack>
      </Stack>
    </AppShell>
  )
}
