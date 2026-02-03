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

import { ApiError, api } from '../utils/api'

type ApiSource = 'trustpilot' | 'tripadvisor' | 'google_play' | 'app_store' | 'manual'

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
    placeholder: 'https://play.google.com/store/apps/details?id=com.company.app',
    supported: false,
  },
  app_store: {
    label: 'App Store',
    placeholder: 'https://apps.apple.com/app/id123456789',
    supported: false,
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

  async function onSubmit() {
    setError(null)

    if (!target.trim()) {
      setError('Company / App URL is required.')
      return
    }

    if (!sourceSupported) {
      setError(`${SOURCE_META[source].label} is not supported in this MVP yet.`)
      return
    }

    setLoading(true)
    try {
      const res = await api.createRun({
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
      })

      localStorage.setItem('pfl:lastRunId', String(res.run_id))
      // Keep the processing panel visible on the home page.
      navigate(`/`, { replace: true })
    } catch (e) {
      if (e instanceof ApiError) {
        setError(`${e.message}`)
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
              <RadioGroup row value={source} onChange={(e) => setSource(e.target.value as ApiSource)}>
                <FormControlLabel value="trustpilot" control={<Radio />} label="Trustpilot" />
                <FormControlLabel value="tripadvisor" control={<Radio />} label="TripAdvisor" />
                <FormControlLabel value="google_play" control={<Radio />} label="Google Play" disabled />
                <FormControlLabel value="app_store" control={<Radio />} label="App Store" disabled />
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
