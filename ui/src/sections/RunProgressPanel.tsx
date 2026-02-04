import { useEffect, useMemo, useRef, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  LinearProgress,
  Stack,
  Typography,
} from '@mui/material'
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline'
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutline'
import HourglassEmptyIcon from '@mui/icons-material/HourglassEmpty'
import AutorenewIcon from '@mui/icons-material/Autorenew'

import { api } from '../utils/api'
import type { RunStatusResponse } from '../utils/api'

type StepKey = 1 | 2 | 3 | 4 | 5 | 6

type UiStep = {
  step: StepKey
  label: string
  // optional right-side counter text
  right?: (s: RunStatusResponse) => string
}

const UI_STEPS: UiStep[] = [
  {
    step: 1,
    label: 'Fetching reviews',
    right: (s) => {
      const apiStep = s.steps.find((x) => x.index === 1)
      return apiStep?.detail ? String(apiStep.detail) : ''
    },
  },
  {
    step: 2,
    label: 'Analyzing feedback',
    right: (s) => {
      const apiStep = s.steps.find((x) => x.index === 2)
      return apiStep?.detail ? String(apiStep.detail) : ''
    },
  },
  {
    step: 3,
    label: 'Prioritizing issues',
    right: (s) => {
      const apiStep = s.steps.find((x) => x.index === 3)
      return apiStep?.detail ? String(apiStep.detail) : ''
    },
  },
  {
    step: 4,
    label: 'Generating user stories',
    right: (s) => {
      const apiStep = s.steps.find((x) => x.index === 4)
      return apiStep?.detail ? String(apiStep.detail) : ''
    },
  },
  {
    step: 5,
    label: 'Creating Jira tickets (sim)',
    right: (s) => {
      const apiStep = s.steps.find((x) => x.index === 5)
      return apiStep?.detail ? String(apiStep.detail) : ''
    },
  },
  {
    step: 6,
    label: 'Creating notifications (sim)',
    right: (s) => {
      const apiStep = s.steps.find((x) => x.index === 6)
      return apiStep?.detail ? String(apiStep.detail) : ''
    },
  },
]

function statusChip(status: RunStatusResponse['steps'][number]['state']) {
  switch (status) {
    case 'done':
      return { icon: <CheckCircleOutlineIcon fontSize="small" />, color: 'success' as const, label: 'Done' }
    case 'failed':
      return { icon: <ErrorOutlineIcon fontSize="small" />, color: 'error' as const, label: 'Failed' }
    case 'running':
      return { icon: <AutorenewIcon fontSize="small" />, color: 'primary' as const, label: 'Running' }
    case 'waiting':
    default:
      return { icon: <HourglassEmptyIcon fontSize="small" />, color: 'default' as const, label: 'Waiting' }
  }
}

function computePollMs(prev: RunStatusResponse | null, next: RunStatusResponse | null) {
  // Poll faster while things are actively changing.
  // Poll slower when nothing is happening to reduce UI jitter and backend load.
  if (!next) return 750

  const terminal = next.status === 'done' || next.status === 'failed'
  if (terminal) return 750

  const hasRunning = next.steps?.some((s) => s.state === 'running')
  if (hasRunning) return 500

  const progressed = !prev ? true : next.percent !== prev.percent
  const countsChanged =
    !prev?.counts ||
    !next.counts ||
    prev.counts.fetched !== next.counts.fetched ||
    prev.counts.analyzed !== next.counts.analyzed ||
    prev.counts.themes !== next.counts.themes ||
    prev.counts.stories !== next.counts.stories ||
    prev.counts.tickets !== next.counts.tickets

  if (progressed || countsChanged) return 650

  return 1500
}

export function RunProgressPanel(props: { runId: number | null }) {
  const { runId } = props

  const canPoll = useMemo(() => Number.isFinite(runId ?? NaN) && (runId ?? 0) > 0, [runId])

  const [status, setStatus] = useState<RunStatusResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const percent = status?.percent ?? 0

  const isTerminal = useMemo(() => {
    if (!status) return false
    return status.status === 'done' || status.status === 'failed'
  }, [status])

  const intervalRef = useRef<number | null>(null)
  const lastStatusRef = useRef<RunStatusResponse | null>(null)
  const pollMsRef = useRef<number>(750)

  useEffect(() => {
    if (!canPoll) return

    let active = true

    async function tick() {
      try {
        const s = await api.getRunStatus(runId!)
        if (!active) return

        // IMPORTANT: only adjust polling after the *first* interval is created.
        // Re-scheduling from inside the very first tick can prevent the normal
        // interval from being established in some browsers.
        const prev = lastStatusRef.current
        lastStatusRef.current = s
        pollMsRef.current = computePollMs(prev, s)

        setStatus(s)
        setError(null)

        // Keep polling even on terminal state.
        // Backend may report terminal before all result rows/counts are committed,
        // and we don't want the UI to freeze with stale values.

        if (intervalRef.current != null && prev != null) {
          window.clearInterval(intervalRef.current)
          intervalRef.current = window.setInterval(tick, pollMsRef.current)
        }
      } catch (e) {
        if (!active) return
        setError(e instanceof Error ? e.message : 'Failed to load status')

        // Back off slightly on errors.
        pollMsRef.current = 2000
        if (intervalRef.current != null) {
          window.clearInterval(intervalRef.current)
          intervalRef.current = window.setInterval(tick, pollMsRef.current)
        }
      }
    }

    // Always restart polling when runId changes.
    if (intervalRef.current != null) {
      window.clearInterval(intervalRef.current)
      intervalRef.current = null
    }

    // Reset polling heuristics on run change.
    lastStatusRef.current = null
    pollMsRef.current = 750

    tick()
    intervalRef.current = window.setInterval(tick, pollMsRef.current)

    return () => {
      active = false
      if (intervalRef.current != null) {
        window.clearInterval(intervalRef.current)
        intervalRef.current = null
      }
    }
  }, [canPoll, runId])

  // Never stop polling on terminal state.
  // Reason: backend can mark the run terminal before downstream tables/counts are committed,
  // so the UI would freeze at 0% (or stale counts) even though subsequent GETs would show updates.
  // The run is immutable once fully committed; continuing to poll is harmless.

  if (!canPoll) return null

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={2}>
          <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} alignItems={{ md: 'center' }} justifyContent="space-between">
            <Typography variant="h6" fontWeight={700}>
              Processing...
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Run ID: <b>{runId}</b>
            </Typography>
          </Stack>

          {error && <Alert severity="error">{error}</Alert>}
          {status?.error && <Alert severity="error">{status.error}</Alert>}

          <Box>
            <LinearProgress variant="determinate" value={percent} />
            <Stack
              direction={{ xs: 'column', md: 'row' }}
              spacing={1}
              alignItems={{ md: 'center' }}
              justifyContent="space-between"
              sx={{ mt: 1 }}
            >
              <Typography variant="body2" color="text.secondary">
                {percent}% complete
              </Typography>
              {!!status?.counts && (
                <Typography variant="body2" color="text.secondary" sx={{ textAlign: { xs: 'left', md: 'right' } }}>
                  {status.counts.fetched} fetched • {status.counts.analyzed} analyzed • {status.counts.themes} themes • {status.counts.stories} stories • {status.counts.tickets} tickets
                </Typography>
              )}
            </Stack>
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5 }}>
              Polling every {Math.round(pollMsRef.current)}ms
            </Typography>
          </Box>

          <Stack spacing={1}>
            {UI_STEPS.map((uiStep) => {
              const apiStep = status?.steps.find((s) => s.index === uiStep.step)
              const st = apiStep?.state ?? 'waiting'
              const chip = statusChip(st)

              return (
                <Stack
                  key={uiStep.step}
                  direction={{ xs: 'column', md: 'row' }}
                  spacing={1}
                  alignItems={{ md: 'center' }}
                  justifyContent="space-between"
                  sx={{
                    border: '1px solid',
                    borderColor: 'divider',
                    borderRadius: 1,
                    px: 1.5,
                    py: 1,
                  }}
                >
                  <Stack direction="row" spacing={1} alignItems="center">
                    <Chip size="small" icon={chip.icon} color={chip.color} label={chip.label} variant={chip.color === 'default' ? 'outlined' : 'filled'} />
                    <Typography fontWeight={600}>{`${uiStep.step}/6 ${uiStep.label}`}</Typography>
                  </Stack>

                  <Typography variant="body2" color="text.secondary">
                    {status && uiStep.right ? uiStep.right(status) : ''}
                  </Typography>
                </Stack>
              )
            })}
          </Stack>

          {status && isTerminal && (
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} justifyContent="flex-end">
              <Button component={RouterLink} to={`/runs/${runId}/results`} variant="contained">
                View Results
              </Button>
            </Stack>
          )}
        </Stack>
      </CardContent>
    </Card>
  )
}
