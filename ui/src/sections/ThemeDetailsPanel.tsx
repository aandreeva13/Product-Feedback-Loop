import { useEffect, useState } from 'react'
import { Alert, Card, CardContent, Chip, Divider, Stack, Typography } from '@mui/material'

import { api } from '../utils/api'

export function ThemeDetailsPanel(props: { runId: number; theme: string }) {
  const { runId, theme } = props

  const [data, setData] = useState<Awaited<ReturnType<typeof api.getThemeDetail>> | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .getThemeDetail(runId, theme)
      .then((d) => {
        setData(d)
        setError(null)
      })
      .catch((e) => {
        setError(e instanceof Error ? e.message : 'Failed to load theme')
        setData(null)
      })
  }, [runId, theme])

  if (error) return <Alert severity="error">{error}</Alert>

  return (
    <Card variant="outlined">
      <CardContent>
        {!data ? (
          <Typography variant="body2" color="text.secondary">
            Loading…
          </Typography>
        ) : (
          <Stack spacing={2}>
            {data.related_story && (
              <>
                <Typography variant="subtitle1" fontWeight={700}>
                  Related user story
                </Typography>
                <Typography fontWeight={700}>{data.related_story.title}</Typography>
                <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>
                  {data.related_story.story}
                </Typography>
                <Divider />
              </>
            )}

            {data.related_ticket && (
              <>
                <Typography variant="subtitle1" fontWeight={700}>
                  Related Jira ticket
                </Typography>
                <Typography variant="body2">{data.related_ticket.issue_key}</Typography>
                <Divider />
              </>
            )}

            <Typography variant="subtitle1" fontWeight={700}>
              Analyzed items (sample)
            </Typography>

            {(data.items ?? []).slice(0, 20).map((it, idx) => (
              <Card key={idx} variant="outlined" sx={{ bgcolor: 'background.default' }}>
                <CardContent>
                  <Stack spacing={1}>
                    <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
                      <Chip size="small" label={it.intent} />
                      <Chip size="small" label={it.sentiment} />
                      <Chip size="small" color={it.severity === 'CRITICAL' ? 'error' : it.severity === 'HIGH' ? 'warning' : 'default'} label={it.severity} />
                    </Stack>
                    <Typography fontWeight={700}>{it.summary}</Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: 'pre-wrap' }}>
                      {it.cleaned_text}
                    </Typography>
                  </Stack>
                </CardContent>
              </Card>
            ))}
          </Stack>
        )}
      </CardContent>
    </Card>
  )
}
