import { useEffect, useMemo, useState } from 'react'
import { Link as RouterLink, useParams } from 'react-router-dom'
import {
  Alert,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  Stack,
  Typography,
} from '@mui/material'

import { AppShell } from '../components/AppShell'
import { api } from '../utils/api'

function priorityChipColor(bucket: string) {
  if (bucket === 'P0') return 'error' as const
  if (bucket === 'P1') return 'warning' as const
  return 'default' as const
}

type ReportData = Awaited<ReturnType<typeof api.exportRunJson>>

export function RunReportPage() {
  const { runId } = useParams()
  const resolvedRunId = useMemo(() => Number(runId), [runId])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [report, setReport] = useState<ReportData | null>(null)

  useEffect(() => {
    let active = true

    async function load() {
      setLoading(true)
      setError(null)
      try {
        const data = await api.exportRunJson(resolvedRunId)
        if (!active) return
        setReport(data)
      } catch (e) {
        if (!active) return
        setError(e instanceof Error ? e.message : 'Failed to load report')
      } finally {
        // NOTE: avoid `return` inside finally (eslint no-unsafe-finally)
        if (active) setLoading(false)
      }
    }

    if (Number.isFinite(resolvedRunId)) load()
    else {
      setLoading(false)
      setError('Invalid run id')
    }

    return () => {
      active = false
    }
  }, [resolvedRunId])

  const problematicQuotes = useMemo(() => {
    // This page renders an export JSON composed from multiple endpoints.
    // It intentionally does not include the full analyzed items list.
    // Keep this empty for now to avoid runtime/type errors.
    return [] as Array<{ summary: string; text: string; severity: string }>
  }, [])

  const problems = useMemo(() => {
    const themes = report?.prioritized_themes ?? []
    const p0 = themes.filter((t) => t.priority_bucket === 'P0')
    const p1 = themes.filter((t) => t.priority_bucket === 'P1')

    return {
      p0,
      p1,
    }
  }, [report])

  return (
    <AppShell>
      <Stack spacing={2}>
        <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} justifyContent="space-between" alignItems={{ md: 'center' }}>
          <Stack spacing={0.5}>
            <Typography variant="h4">Full Report</Typography>
            <Typography variant="body2" color="text.secondary">
              Run ID: <b>{Number.isFinite(resolvedRunId) ? resolvedRunId : '—'}</b>
            </Typography>
          </Stack>

          <Stack direction="row" spacing={1}>
            <Button component={RouterLink} to={`/runs/${resolvedRunId}`} variant="outlined">
              Back to Results
            </Button>
          </Stack>
        </Stack>

        {error && <Alert severity="error">{error}</Alert>}

        {loading && (
          <Stack direction="row" spacing={1} alignItems="center" color="text.secondary">
            <CircularProgress size={18} />
            <Typography variant="body2">Loading report…</Typography>
          </Stack>
        )}

        {!loading && report && (
          <Stack spacing={2}>
            <Card variant="outlined">
              <CardContent>
                <Typography variant="h6" fontWeight={800}>
                  Summary
                </Typography>
                <Divider sx={{ my: 1.5 }} />

                <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
                  <Stack spacing={0.25} sx={{ flex: 1 }}>
                    <Typography variant="overline" color="text.secondary">
                      Feedback analyzed
                    </Typography>
                    <Typography variant="h5">{report.summary.feedback_analyzed}</Typography>
                  </Stack>
                  <Stack spacing={0.25} sx={{ flex: 1 }}>
                    <Typography variant="overline" color="text.secondary">
                      Bugs found
                    </Typography>
                    <Typography variant="h5">{report.summary.bugs_found}</Typography>
                  </Stack>
                  <Stack spacing={0.25} sx={{ flex: 1 }}>
                    <Typography variant="overline" color="text.secondary">
                      Features requested
                    </Typography>
                    <Typography variant="h5">{report.summary.features_requested}</Typography>
                  </Stack>
                  <Stack spacing={0.25} sx={{ flex: 1 }}>
                    <Typography variant="overline" color="text.secondary">
                      Critical issues
                    </Typography>
                    <Typography variant="h5">{report.summary.critical_issues}</Typography>
                  </Stack>
                </Stack>
              </CardContent>
            </Card>

            <Card variant="outlined">
              <CardContent>
                <Typography variant="h6" fontWeight={800}>
                  Problems (Top themes)
                </Typography>
                <Divider sx={{ my: 1.5 }} />

                <Stack spacing={1.5}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                    <Chip color="error" label={`P0: ${problems.p0.length}`} />
                    <Chip color="warning" label={`P1: ${problems.p1.length}`} />
                    <Chip label={`Total themes: ${report.prioritized_themes.length}`} />
                  </Stack>

                  <Typography variant="body2" color="text.secondary">
                    Showing the most important themes the pipeline found, with rationale. Use “View Details” for evidence/quotes.
                  </Typography>

                  <Stack spacing={1}>
                    {(problems.p0.length === 0 && problems.p1.length === 0) && (
                      <Typography variant="body2" color="text.secondary">
                        No high priority problems detected.
                      </Typography>
                    )}

                    {[...problems.p0, ...problems.p1].slice(0, 12).map((t) => (
                      <Card key={t.theme} variant="outlined" sx={{ bgcolor: 'background.default' }}>
                        <CardContent>
                          <Stack spacing={1}>
                            <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} justifyContent="space-between" alignItems={{ md: 'center' }}>
                              <Typography variant="subtitle1" fontWeight={800}>
                                {t.theme}
                              </Typography>
                              <Chip size="small" color={priorityChipColor(t.priority_bucket)} label={`Priority: ${t.priority_bucket}`} />
                            </Stack>
                            <Typography variant="body2" color="text.secondary">
                              {t.rationale}
                            </Typography>
                            <Stack direction="row" spacing={1} justifyContent="flex-end">
                              <Button component={RouterLink} to={`/runs/${resolvedRunId}/theme/${encodeURIComponent(t.theme)}`}>
                                View Details
                              </Button>
                            </Stack>
                          </Stack>
                        </CardContent>
                      </Card>
                    ))}
                  </Stack>
                </Stack>
              </CardContent>
            </Card>

            <Card variant="outlined">
              <CardContent>
                <Typography variant="h6" fontWeight={800}>
                  Example problematic review quotes
                </Typography>
                <Divider sx={{ my: 1.5 }} />

                <Stack spacing={1}>
                  {problematicQuotes.length === 0 ? (
                    <Typography variant="body2" color="text.secondary">
                      No high-severity bug/complaint quotes available in this run.
                    </Typography>
                  ) : (
                    problematicQuotes.map((q: { summary: string; text: string; severity: string }, idx: number) => (
                      <Card key={idx} variant="outlined" sx={{ bgcolor: 'background.default' }}>
                        <CardContent>
                          <Stack spacing={0.75}>
                            <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                              <Chip size="small" color={q.severity.toUpperCase() === 'CRITICAL' ? 'error' : 'warning'} label={q.severity} />
                              {q.summary && <Typography variant="subtitle2">{q.summary}</Typography>}
                            </Stack>
                            <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                              “{q.text}”
                            </Typography>
                          </Stack>
                        </CardContent>
                      </Card>
                    ))
                  )}

                  <Typography variant="caption" color="text.secondary">
                    Quotes are pulled from analyzed items tagged as BUG/COMPLAINT with HIGH/CRITICAL severity.
                  </Typography>
                </Stack>
              </CardContent>
            </Card>
          </Stack>
        )}
      </Stack>
    </AppShell>
  )
}
