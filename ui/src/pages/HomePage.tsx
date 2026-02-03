import { Alert, Stack } from '@mui/material'
import { useEffect, useState } from 'react'

import { AppShell } from '../components/AppShell'
import { AnalyzeForm } from '../sections/AnalyzeForm'
import { ProcessingPanel } from '../sections/ProcessingPanel'
import { api, ApiError } from '../utils/api'

export function HomePage() {
  const [backendError, setBackendError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true

    api
      .health()
      .then(() => {
        if (alive) setBackendError(null)
      })
      .catch((e) => {
        if (!alive) return

        if (e instanceof ApiError) {
          setBackendError(`Backend not reachable at ${import.meta.env.VITE_API_BASE_URL}. ${e.message}`)
        } else {
          setBackendError(`Backend not reachable at ${import.meta.env.VITE_API_BASE_URL}.`)
        }
      })

    return () => {
      alive = false
    }
  }, [])

  return (
    <AppShell>
      <Stack spacing={3} sx={{ maxWidth: 920, mx: 'auto' }}>
        {backendError && <Alert severity="error">{backendError}</Alert>}
        <AnalyzeForm />
        <ProcessingPanel />
      </Stack>
    </AppShell>
  )
}
