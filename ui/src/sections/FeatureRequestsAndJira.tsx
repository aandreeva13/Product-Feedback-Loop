import { useEffect, useMemo, useState } from 'react'
import { Link as RouterLink } from 'react-router-dom'
import {
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'

import { api } from '../utils/api'
import { downloadJson } from '../utils/download'

type FeatureRow = {
  theme: string
  sentiment?: string
  priority_bucket?: string
}

function sentimentChipColor(sentiment: string) {
  const s = sentiment.toLowerCase()
  if (s.includes('negative')) return 'error' as const
  if (s.includes('positive')) return 'success' as const
  return 'default' as const
}

function priorityChipColor(bucket: string) {
  if (bucket === 'P0') return 'error' as const
  if (bucket === 'P1') return 'warning' as const
  if (bucket === 'P2') return 'info' as const
  return 'default' as const
}

export function FeatureRequestsAndJira(props: { runId: number }) {
  const { runId } = props

  const [themes, setThemes] = useState<Awaited<ReturnType<typeof api.getPrioritizedThemes>>>([])
  const [stories, setStories] = useState<Awaited<ReturnType<typeof api.getUserStories>>>([])
  const [jira, setJira] = useState<Awaited<ReturnType<typeof api.getJiraSimResults>>>([])
  const [notif, setNotif] = useState<Awaited<ReturnType<typeof api.getNotificationSimResults>>>([])

  const [featureRows, setFeatureRows] = useState<FeatureRow[]>([])

  useEffect(() => {
    api.getPrioritizedThemes(runId).then(setThemes).catch(() => setThemes([]))
    api.getUserStories(runId).then(setStories).catch(() => setStories([]))
    api.getJiraSimResults(runId).then(setJira).catch(() => setJira([]))
    api.getNotificationSimResults(runId).then(setNotif).catch(() => setNotif([]))
  }, [runId])

  const storyByTheme = useMemo(() => {
    const m = new Map<string, (typeof stories)[number]>()
    for (const s of stories) m.set(s.theme, s)
    return m
  }, [stories])

  // Feature Requests list: themes with type FeatureRequest OR bucket P2/P3.
  // We don’t have type on prioritized themes, so we infer via theme detail (top intent).
  useEffect(() => {
    let active = true

    async function load() {
      const candidates = themes.filter((t) => t.priority_bucket === 'P2' || t.priority_bucket === 'P3')

      const detailed = await Promise.all(
        candidates.map(async (t) => {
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

            return {
              theme: t.theme,
              priority_bucket: t.priority_bucket,
              topIntent,
              sentiment: topSentiment,
            }
          } catch {
            return { theme: t.theme, priority_bucket: t.priority_bucket, topIntent: undefined, sentiment: undefined }
          }
        }),
      )

      const inferredFeatures = detailed
        .filter((d) => d.topIntent === 'FeatureRequest' || d.priority_bucket === 'P2' || d.priority_bucket === 'P3')
        .map((d) => ({ theme: d.theme, sentiment: d.sentiment, priority_bucket: d.priority_bucket }))

      if (!active) return
      setFeatureRows(inferredFeatures)
    }

    load()

    return () => {
      active = false
    }
  }, [runId, themes])

  const jiraRows = useMemo(() => {
    return jira.map((j) => {
      const story = storyByTheme.get(j.theme)
      const prio = themes.find((t) => t.theme === j.theme)?.priority_bucket ?? '—'

      return {
        issue_key: j.issue_key,
        title: story?.title ?? j.theme,
        priority: prio,
        status: 'Created',
      }
    })
  }, [jira, storyByTheme, themes])

  const criticalPreview = useMemo(() => {
    const first = notif.find((n) => n.critical_alert_preview)
    return first?.critical_alert_preview ?? null
  }, [notif])

  async function onViewFullReport() {
    const payload = await api.exportRunJson(runId)
    downloadJson(`pfl-run-${runId}.json`, payload)
  }

  return (
    <Stack spacing={2}>
      <Typography variant="h6" fontWeight={800}>
        Feature Requests & Tickets
      </Typography>

      {/* Feature Requests list */}
      <Card variant="outlined">
        <CardContent>
          <Stack spacing={1}>
            <Typography variant="subtitle1" fontWeight={800}>
              Feature Requests
            </Typography>
            <Divider />

            {featureRows.length === 0 ? (
              <Typography variant="body2" color="text.secondary">
                —
              </Typography>
            ) : (
              <Stack spacing={1}>
                {featureRows.map((f) => (
                  <Stack key={f.theme} direction={{ xs: 'column', md: 'row' }} spacing={1} alignItems={{ md: 'center' }} justifyContent="space-between">
                    <Typography fontWeight={700}>{f.theme}</Typography>
                    <Stack direction="row" spacing={1} flexWrap="wrap">
                      {f.sentiment && <Chip size="small" color={sentimentChipColor(f.sentiment)} label={f.sentiment} />}
                      {f.priority_bucket && <Chip size="small" color={priorityChipColor(f.priority_bucket)} label={f.priority_bucket} />}
                    </Stack>
                  </Stack>
                ))}
              </Stack>
            )}
          </Stack>
        </CardContent>
      </Card>

      {/* Generated Jira Tickets table (simulation) */}
      <Card variant="outlined">
        <CardContent>
          <Typography variant="subtitle1" fontWeight={800} sx={{ mb: 1 }}>
            Generated Jira Tickets (sim)
          </Typography>

          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>ID</TableCell>
                <TableCell>Title</TableCell>
                <TableCell>Priority</TableCell>
                <TableCell>Status</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {jiraRows.map((r) => (
                <TableRow key={r.issue_key}>
                  <TableCell>{r.issue_key}</TableCell>
                  <TableCell>{r.title}</TableCell>
                  <TableCell>{r.priority}</TableCell>
                  <TableCell>{r.status}</TableCell>
                </TableRow>
              ))}
              {jiraRows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={4}>
                    <Typography variant="body2" color="text.secondary">
                      —
                    </Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Notification status (critical-only) */}
      <Card variant="outlined">
        <CardContent>
          <Stack spacing={1}>
            <Typography variant="subtitle1" fontWeight={800}>
              Notification status (critical-only)
            </Typography>
            <Divider />

            {criticalPreview ? (
              <>
                <Typography variant="body2" color="text.secondary">
                  Slack notification would be sent to <b>#product-alerts</b> …
                </Typography>
                <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                  {criticalPreview}
                </Typography>
              </>
            ) : (
              <Typography variant="body2" color="text.secondary">
                No critical issues detected → no notification generated.
              </Typography>
            )}

            <Stack direction={{ xs: 'column', md: 'row' }} spacing={1} justifyContent="flex-end" sx={{ pt: 1 }}>
              <Button component={RouterLink} to="/" variant="outlined">
                Analyze More
              </Button>
              <Button onClick={onViewFullReport} variant="contained">
                View Full Report
              </Button>
            </Stack>
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  )
}
