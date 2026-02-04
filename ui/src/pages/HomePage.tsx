import { Alert, Stack } from '@mui/material'
import { useEffect, useState } from 'react'

import { AppShell } from '../components/AppShell'
import { AnalyzeForm } from '../sections/AnalyzeForm'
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
          const base = String(import.meta.env.VITE_API_BASE_URL ?? '')
          const details = e.debug?.responseText ? ` Details: ${e.debug.responseText}` : ''

          // Only show network/CORS banner for thrown fetch failures.
          if (e.message.toLowerCase().includes('network/cors')) {
            setBackendError(`Backend not reachable at ${base}.${details}`)
          } else {
            setBackendError(`Backend HTTP error while probing /api/health at ${base}.${details}`)
          }
        } else {
          setBackendError(`Backend not reachable at ${String(import.meta.env.VITE_API_BASE_URL ?? '')}.`)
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
      </Stack>
    </AppShell>
  )
}
