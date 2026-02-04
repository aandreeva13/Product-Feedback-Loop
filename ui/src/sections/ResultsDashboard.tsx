import { useEffect, useMemo, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import {
  Alert,
  Button,
  Card,
  CardActions,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  Stack,
  Typography,
} from '@mui/material'
import DownloadIcon from '@mui/icons-material/Download'

import { api } from '../utils/api'
import { downloadJson } from '../utils/download'

function sentimentChipColor(sentiment: string) {
  const s = sentiment.toLowerCase()
  if (s.includes('negative')) return 'error' as const
  if (s.includes('positive')) return 'success' as const
  return 'default' as const
}

function priorityChipColor(bucket: string) {
  if (bucket === 'P0') return 'error' as const
  if (bucket === 'P1') return 'warning' as const
  return 'default' as const
}

type ThemeCardModel = {
  theme: string
  priority_bucket: string
  priority_score: number
  rationale: string
  evidence: Record<string, unknown>
  story?: { title: string; story: string } | null
  quotes: string[]
  // derived
  sentiment?: string
  type?: string
}

export function ResultsDashboard(props: { runId: number }) {
  const { runId } = props

  const [summary, setSummary] = useState<Awaited<ReturnType<typeof api.getRunSummary>> | null>(null)
  const [themes, setThemes] = useState<Awaited<ReturnType<typeof api.getPrioritizedThemes>>>([])
  const [stories, setStories] = useState<Awaited<ReturnType<typeof api.getUserStories>>>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [exporting, setExporting] = useState(false)

  // Source of truth is the route param; do not persist "current run" in localStorage.

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)

    Promise.all([api.getRunSummary(runId), api.getPrioritizedThemes(runId), api.getUserStories(runId)])
      .then(([s, t, us]) => {
        if (!active) return
        setSummary(s)
        setThemes(t)
        setStories(us)
      })
      .catch((e) => {
        if (!active) return
        setError(e instanceof Error ? e.message : 'Failed to load results')
      })
      .finally(() => {
        if (!active) return
        setLoading(false)
      })

    return () => {
      active = false
    }
  }, [runId])

  const storyByTheme = useMemo(() => {
    const m = new Map<string, (typeof stories)[number]>()
    for (const s of stories) m.set(s.theme, s)
    return m
  }, [stories])

  const criticalThemes = themes.filter((t) => t.priority_bucket === 'P0')
  const highThemes = themes.filter((t) => t.priority_bucket === 'P1')

  const [criticalCards, setCriticalCards] = useState<ThemeCardModel[]>([])
  const [highCards, setHighCards] = useState<ThemeCardModel[]>([])

  useEffect(() => {
    let active = true

    async function hydrate() {
      const toCard = async (t: (typeof themes)[number]): Promise<ThemeCardModel> => {
        // Quotes/sentiment/type come from the theme detail endpoint.
        // Keep this lightweight: only fetch details for P0/P1.
        try {
          const detail = await api.getThemeDetail(runId, t.theme)
          const intents = new Map<string, number>()
          const sentiments = new Map<string, number>()

          for (const it of detail.items ?? []) {
            intents.set(it.intent, (intents.get(it.intent) ?? 0) + 1)
            sentiments.set(it.sentiment, (sentiments.get(it.sentiment) ?? 0) + 1)
          }

          const topIntent = [...intents.entries()].sort((a, b) => b[1] - a[1])[0]?.[0]
          const topSentiment = [...sentiments.entries()].sort((a, b) => b[1] - a[1])[0]?.[0]

          const quotes = (detail.sample_quotes ?? []).slice(0, 2)

          const story = storyByTheme.get(t.theme)
          return {
            theme: t.theme,
            priority_bucket: t.priority_bucket,
            priority_score: t.priority_score,
            rationale: t.rationale,
            evidence: t.evidence,
            story: story ? { title: story.title, story: story.story } : null,
            quotes,
            sentiment: topSentiment,
            type: topIntent,
          }
        } catch {
          const story = storyByTheme.get(t.theme)
          return {
            theme: t.theme,
            priority_bucket: t.priority_bucket,
            priority_score: t.priority_score,
            rationale: t.rationale,
            evidence: t.evidence,
            story: story ? { title: story.title, story: story.story } : null,
            quotes: [],
          }
        }
      }

      const [crit, high] = await Promise.all([
        Promise.all(criticalThemes.map(toCard)),
        Promise.all(highThemes.map(toCard)),
      ])

      if (!active) return
      setCriticalCards(crit)
      setHighCards(high)
    }

    hydrate()

    return () => {
      active = false
    }
  }, [runId, criticalThemes, highThemes, storyByTheme])

  async function onExport() {
    setExporting(true)
    try {
      const payload = await api.exportRunJson(runId)
      downloadJson(`pfl-run-${runId}.json`, payload)
    } finally {
      setExporting(false)
    }
  }

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: 'column', md: 'row' }} spacing={2} alignItems={{ md: 'center' }} justifyContent="space-between">
        <Typography variant="h6" fontWeight={700}>
          Analysis Results
        </Typography>

        <Button variant="outlined" startIcon={<DownloadIcon />} onClick={onExport} disabled={exporting}>
          {exporting ? 'Exporting…' : 'Export JSON'}
        </Button>
      </Stack>

      {error && <Alert severity="error">{error}</Alert>}

      {/* Top summary cards */}
      <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
        <Card variant="outlined" sx={{ flex: 1 }}>
          <CardContent>
            <Typography variant="overline" color="text.secondary">
              Feedback analyzed
            </Typography>
            <Typography variant="h4">{summary?.feedback_analyzed ?? '—'}</Typography>
          </CardContent>
        </Card>
        <Card variant="outlined" sx={{ flex: 1 }}>
          <CardContent>
            <Typography variant="overline" color="text.secondary">
              Bugs found
            </Typography>
            <Typography variant="h4">{summary?.bugs_found ?? '—'}</Typography>
          </CardContent>
        </Card>
        <Card variant="outlined" sx={{ flex: 1 }}>
          <CardContent>
            <Typography variant="overline" color="text.secondary">
              Features requested
            </Typography>
            <Typography variant="h4">{summary?.features_requested ?? '—'}</Typography>
          </CardContent>
        </Card>
        <Card variant="outlined" sx={{ flex: 1 }}>
          <CardContent>
            <Typography variant="overline" color="text.secondary">
              Critical issues
            </Typography>
            <Typography variant="h4">{summary?.critical_issues ?? '—'}</Typography>
          </CardContent>
        </Card>
      </Stack>

      {loading && (
        <Stack direction="row" spacing={1} alignItems="center" color="text.secondary">
          <CircularProgress size={18} />
          <Typography variant="body2">Loading results…</Typography>
        </Stack>
      )}

      {/* Critical */}
      <Stack spacing={1}>
        <Typography variant="subtitle1" fontWeight={800}>
          CRITICAL ISSUES
        </Typography>
        <Divider />

        {criticalCards.length === 0 && !loading ? (
          <Typography variant="body2" color="text.secondary">
            —
          </Typography>
        ) : (
          <Stack spacing={2}>
            {criticalCards.map((c) => (
              <Card key={c.theme} variant="outlined">
                <CardContent>
                  <Stack spacing={1}>
                    <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} alignItems={{ md: 'center' }} justifyContent="space-between">
                      <Stack spacing={0.5}>
                        <Typography variant="h6" fontWeight={800}>
                          {c.theme}
                        </Typography>
                        {c.quotes.length > 0 && (
                          <Typography variant="body2" color="text.secondary" sx={{ fontStyle: 'italic' }}>
                            “{c.quotes[0]}”
                            {c.quotes.length > 1 ? ` + “${c.quotes[1]}”` : ''}
                          </Typography>
                        )}
                      </Stack>
                      <Stack direction="row" spacing={1} flexWrap="wrap" justifyContent={{ xs: 'flex-start', md: 'flex-end' }}>
                        {c.sentiment && <Chip size="small" color={sentimentChipColor(c.sentiment)} label={`Sentiment: ${c.sentiment}`} />}
                        <Chip size="small" color={priorityChipColor(c.priority_bucket)} label={`Priority: ${c.priority_bucket}`} />
                        {c.type && <Chip size="small" variant="outlined" label={`Type: ${c.type}`} />}
                      </Stack>
                    </Stack>

                    {c.story && (
                      <Card variant="outlined" sx={{ bgcolor: 'background.default' }}>
                        <CardContent>
                          <Typography variant="subtitle2" fontWeight={800}>
                            Generated User Story
                          </Typography>
                          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5, whiteSpace: 'pre-wrap' }}>
                            {c.story.story}
                          </Typography>
                        </CardContent>
                      </Card>
                    )}

                    <Typography variant="body2" color="text.secondary">
                      {c.rationale}
                    </Typography>
                  </Stack>
                </CardContent>
                <CardActions sx={{ justifyContent: 'flex-end' }}>
                  <Button component={RouterLink} to={`/runs/${runId}/theme/${encodeURIComponent(c.theme)}`}>
                    View Details
                  </Button>
                </CardActions>
              </Card>
            ))}
          </Stack>
        )}
      </Stack>

      {/* High priority */}
      <Stack spacing={1}>
        <Typography variant="subtitle1" fontWeight={800}>
          HIGH PRIORITY
        </Typography>
        <Divider />

        {highCards.length === 0 && !loading ? (
          <Typography variant="body2" color="text.secondary">
            —
          </Typography>
        ) : (
          <Stack spacing={2}>
            {highCards.map((c) => (
              <Card key={c.theme} variant="outlined">
                <CardContent>
                  <Stack spacing={1}>
                    <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} alignItems={{ md: 'center' }} justifyContent="space-between">
                      <Typography variant="subtitle1" fontWeight={800}>
                        {c.theme}
                      </Typography>
                      <Stack direction="row" spacing={1} flexWrap="wrap">
                        {c.sentiment && <Chip size="small" color={sentimentChipColor(c.sentiment)} label={`Sentiment: ${c.sentiment}`} />}
                        <Chip size="small" color={priorityChipColor(c.priority_bucket)} label={`Priority: ${c.priority_bucket}`} />
                        {c.type && <Chip size="small" variant="outlined" label={`Type: ${c.type}`} />}
                      </Stack>
                    </Stack>

                    <Typography variant="body2" color="text.secondary">
                      {c.rationale}
                    </Typography>
                  </Stack>
                </CardContent>
                <CardActions sx={{ justifyContent: 'flex-end' }}>
                  <Button component={RouterLink} to={`/runs/${runId}/theme/${encodeURIComponent(c.theme)}`}>
                    View Details
                  </Button>
                </CardActions>
              </Card>
            ))}
          </Stack>
        )}
      </Stack>
    </Stack>
  )
}
