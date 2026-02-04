import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  FormControl,
  FormControlLabel,
  FormLabel,
  Grid,
  InputLabel,
  MenuItem,
  Radio,
  RadioGroup,
  Select,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from '@mui/material'
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined'

import { ApiError, apiFetch } from '../utils/api'

type ApiSource = 'trustpilot' | 'tripadvisor' | 'google_play' | 'apple_app_store' | 'manual'

const SOURCE_META: Record<Exclude<ApiSource, 'manual'> | 'manual', { label: string; placeholder: string; supported: boolean }> = {
  trustpilot: {
    label: 'Trustpilot',
    placeholder: 'https://www.trustpilot.com/review/company.com',
    supported: true,
  },
  tripadvisor: {
    label: 'TripAdvisor',
    placeholder: 'https://www.tripadvisor.com/Hotel_Review-g...-Reviews-...',
    supported: true,
  },
  google_play: {
    label: 'Google Play',
    placeholder: 'https://play.google.com/store/apps/details?id=com.example.app',
    supported: true,
  },
  apple_app_store: {
    label: 'App Store',
    placeholder: 'https://apps.apple.com/us/app/app-name/id123456789',
    supported: true,
  },
  manual: {
    label: 'Manual',
    placeholder: 'Paste reviews (MVP: disabled)',
    supported: false,
  },
}

const RATING_OPTIONS: { label: string; value: number | null }[] = [
  { label: 'All ratings', value: null },
  { label: '1–2 stars', value: 2 },
  { label: '3–5 stars', value: 3 },
]

const PERIOD_OPTIONS: { label: string; value: number | null }[] = [
  { label: 'Any time', value: null },
  { label: 'Last 7 days', value: 7 },
  { label: 'Last 30 days', value: 30 },
  { label: 'Last 90 days', value: 90 },
]

export function AnalyzeForm() {
  const navigate = useNavigate()

  const [source, setSource] = useState<ApiSource>('trustpilot')
  const [target, setTarget] = useState('')
  const [focusKeywords, setFocusKeywords] = useState('')

  const [reviewCount, setReviewCount] = useState(50)
  const [rating, setRating] = useState<number | null>(null)
  const [periodDays, setPeriodDays] = useState<number | null>(30)
  const [onlyNegative, setOnlyNegative] = useState(false)
  const [onlyRecent, setOnlyRecent] = useState(false)

  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const placeholder = useMemo(() => SOURCE_META[source].placeholder, [source])
  const sourceSupported = useMemo(() => SOURCE_META[source].supported, [source])

  const targetValidationError = useMemo(() => {
    const t = target.trim()
    if (!t) return null

    if (source === 'google_play') {
      const looksLikeUrl = /play\.google\.com\/store\/apps\/details\?id=/.test(t)
      const looksLikePkg = /^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)+$/.test(t)
      if (!looksLikeUrl && !looksLikePkg) {
        return 'Google Play target must be a Play Store URL or a package name like com.example.app.'
      }
    }

    if (source === 'apple_app_store') {
      const hasDomain = /apps\.apple\.com\//.test(t)
      const hasId = /\bid\d{6,}\b/.test(t) || /^\d{6,}$/.test(t)
      if (!hasDomain && !hasId) {
        return 'App Store target must be an apps.apple.com URL or an app id like 123456789 / id123456789.'
      }
    }

    return null
  }, [source, target])

  async function onSubmit() {
    setError(null)

    if (!target.trim()) {
      setError('Company / App URL is required.')
      return
    }

    if (targetValidationError) {
      setError(targetValidationError)
      return
    }

    if (!sourceSupported) {
      setError(`${SOURCE_META[source].label} is not supported in this MVP yet.`)
      return
    }

    setLoading(true)
    try {
      const payload = {
        source,
        target: target.trim(),
        item_limit: reviewCount,
        filters: {
          rating,
          period_days: periodDays,
          only_negative: onlyNegative,
          only_recent: onlyRecent,
        },
        focus_keywords: focusKeywords.trim() ? focusKeywords.trim() : null,
        // Hard requirement: LLM is always ON for relevant agents.
        use_llm: true,
      } as const

      const data = (await apiFetch('/api/runs', { method: 'POST', body: JSON.stringify(payload) })) as { run_id?: number }

      console.log('run_id from API:', data.run_id)

      if (!data?.run_id) {
        throw new Error('Missing run_id in /api/runs response: ' + JSON.stringify(data))
      }

      // Source of truth is the route param; do not persist "current run" in localStorage.
      // Use push navigation so browser Back returns to the start screen.
      navigate(`/runs/${data.run_id}/processing`)
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.message.toLowerCase().includes('network/cors')) {
          setError('network/CORS error: cannot reach backend')
        } else if (typeof e.debug?.status === 'number') {
          const body = e.debug?.responseText ? ` Body: ${e.debug.responseText}` : ''
          setError(`HTTP ${e.debug.status}.${body}`)
        } else {
          setError(e.message)
        }
        // Detailed error is always in console via apiFetch logger.
      } else {
        setError(e instanceof Error ? e.message : 'Failed to start run')
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card>
      <CardContent>
        <Stack spacing={2.5}>
          <Stack spacing={0.5}>
            <Typography variant="h5" fontWeight={900}>
              Analyze reviews
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Choose a source, enter a target, and optionally add filters to focus the analysis.
            </Typography>
          </Stack>

          {error && <Alert severity="error">{error}</Alert>}

          <Box>
            <FormControl>
              <FormLabel sx={{ mb: 0.5, fontWeight: 700 }}>Source</FormLabel>
              <RadioGroup
                row
                value={source}
                onChange={(e) => {
                  const next = e.target.value as ApiSource
                  setSource(next)
                  setTarget('')
                  setError(null)
                }}
              >
                <FormControlLabel value="trustpilot" control={<Radio />} label="Trustpilot" />
                <FormControlLabel value="tripadvisor" control={<Radio />} label="TripAdvisor" />
                <FormControlLabel value="google_play" control={<Radio />} label="Google Play" />
                <FormControlLabel value="apple_app_store" control={<Radio />} label="App Store" />
                <FormControlLabel value="manual" control={<Radio />} label="Manual" disabled />
              </RadioGroup>
            </FormControl>
          </Box>

          <Grid container spacing={2}>
            <Grid size={{ xs: 12, md: 8 }}>
              <TextField
                fullWidth
                required
                label="Company / App URL"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                placeholder={placeholder}
                error={Boolean(targetValidationError)}
                helperText={targetValidationError ?? ' '}
              />
            </Grid>
            <Grid size={{ xs: 12, md: 4 }}>
              <TextField
                fullWidth
                label="What are you looking for? (optional)"
                value={focusKeywords}
                onChange={(e) => setFocusKeywords(e.target.value)}
                placeholder="e.g. pricing, login, crashes"
              />
            </Grid>

            <Grid size={{ xs: 12, md: 4 }}>
              <TextField
                fullWidth
                type="number"
                label="Reviews count"
                value={reviewCount}
                onChange={(e) => setReviewCount(Number(e.target.value))}
                inputProps={{ min: 1, max: 500 }}
              />
            </Grid>

            <Grid size={{ xs: 12, md: 4 }}>
              <FormControl fullWidth>
                <InputLabel id="rating-label">Rating</InputLabel>
                <Select
                  labelId="rating-label"
                  label="Rating"
                  value={rating === null ? 'all' : String(rating)}
                  onChange={(e) => {
                    const v = e.target.value
                    setRating(v === 'all' ? null : Number(v))
                  }}
                >
                  {RATING_OPTIONS.map((o) => (
                    <MenuItem key={o.label} value={o.value === null ? 'all' : String(o.value)}>
                      {o.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Grid>

            <Grid size={{ xs: 12, md: 4 }}>
              <FormControl fullWidth>
                <InputLabel id="period-label">Period</InputLabel>
                <Select
                  labelId="period-label"
                  label="Period"
                  value={periodDays === null ? 'any' : String(periodDays)}
                  onChange={(e) => {
                    const v = e.target.value
                    setPeriodDays(v === 'any' ? null : Number(v))
                  }}
                >
                  {PERIOD_OPTIONS.map((o) => (
                    <MenuItem key={o.label} value={o.value === null ? 'any' : String(o.value)}>
                      {o.label}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Grid>

            <Grid size={{ xs: 12 }}>
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} alignItems={{ sm: 'center' }}>
                <FormControlLabel
                  control={<Checkbox checked={onlyNegative} onChange={(e) => setOnlyNegative(e.target.checked)} />}
                  label="Only negative (1–2 stars)"
                />
                <FormControlLabel
                  control={<Checkbox checked={onlyRecent} onChange={(e) => setOnlyRecent(e.target.checked)} />}
                  label="Only recent (last 7 days)"
                />

                <Tooltip title="If some filters aren't supported by the connector, the backend may ignore them or return warnings.">
                  <Box sx={{ ml: { sm: 'auto' }, color: 'text.secondary', display: 'flex', alignItems: 'center', gap: 0.5 }}>
                    <InfoOutlinedIcon fontSize="small" />
                    <Typography variant="caption">Filters</Typography>
                  </Box>
                </Tooltip>
              </Stack>
            </Grid>
          </Grid>

          <Button variant="contained" size="large" onClick={onSubmit} disabled={loading}>
            {loading ? 'Starting…' : 'Fetch & Analyze Reviews'}
          </Button>
        </Stack>
      </CardContent>
    </Card>
  )
}
