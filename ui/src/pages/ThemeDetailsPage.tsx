import { useMemo } from 'react'
import { Link as RouterLink, useParams } from 'react-router-dom'
import { Breadcrumbs, Container, Link, Stack, Typography } from '@mui/material'

import { ThemeDetailsPanel } from '../sections/ThemeDetailsPanel'

export function ThemeDetailsPage() {
  const { runId, theme } = useParams()
  const resolvedRunId = useMemo(() => Number(runId), [runId])
  const resolvedTheme = theme ?? ''

  if (!Number.isFinite(resolvedRunId) || !resolvedTheme) {
    return (
      <Container maxWidth="md" sx={{ py: 4 }}>
        <Typography variant="h6">Invalid theme route.</Typography>
      </Container>
    )
  }

  return (
    <Container maxWidth="lg" sx={{ py: 4 }}>
      <Stack spacing={2}>
        <Breadcrumbs>
          <Link component={RouterLink} to={`/runs/${resolvedRunId}/results`} underline="hover">
            Run #{resolvedRunId}
          </Link>
          <Typography color="text.secondary">{resolvedTheme}</Typography>
        </Breadcrumbs>

        <Typography variant="h4" fontWeight={700}>
          Theme: {resolvedTheme}
        </Typography>

        <ThemeDetailsPanel runId={resolvedRunId} theme={resolvedTheme} />
      </Stack>
    </Container>
  )
}
