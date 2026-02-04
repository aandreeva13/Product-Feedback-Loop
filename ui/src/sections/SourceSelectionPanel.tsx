import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Alert,
  Button,
  Card,
  CardContent,
  FormControl,
  FormControlLabel,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  Switch,
  TextField,
  Typography,
} from '@mui/material'

import { api } from '../utils/api'

type ApiSource = 'trustpilot' | 'tripadvisor' | 'google_play' | 'apple_app_store' | 'manual'

export function SourceSelectionPanel() {
  const navigate = useNavigate()

  const [source, setSource] = useState<ApiSource>('trustpilot')
  const [target, setTarget] = useState('')
  const [itemLimit, setItemLimit] = useState(50)
  const [useLlm, setUseLlm] = useState(false)
  const [focusKeywords, setFocusKeywords] = useState('')

  // simple filter placeholders for now (accepted by API)
  const [onlyNegative, setOnlyNegative] = useState(false)
  const [onlyRecent, setOnlyRecent] = useState(false)
  const [rating, setRating] = useState<number | ''>('')
  const [periodDays, setPeriodDays] = useState<number | ''>('')

  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function onSubmit() {
    setError(null)
    setLoading(true)
    try {
      const res = await api.createRun({
        source,
        target,
        item_limit: itemLimit,
        filters: {
          rating: rating === '' ? null : rating,
          period_days: periodDays === '' ? null : periodDays,
          only_negative: onlyNegative,
          only_recent: onlyRecent,
        },
        focus_keywords: focusKeywords || null,
        // Hard requirement: UI must not expose this; it's always ON.
        use_llm: true,
      })

      // Source of truth is the route param; do not persist "current run" in localStorage.
      navigate(`/runs/${res.run_id}/processing`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create run')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={2}>
          <Typography variant="h6" fontWeight={700}>
            Screen 1 — Source + Target + Filters
          </Typography>

          {error && <Alert severity="error">{error}</Alert>}

          <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
            <FormControl fullWidth>
              <InputLabel id="source-label">Source</InputLabel>
              <Select
                labelId="source-label"
                label="Source"
                value={source}
                onChange={(e) => setSource(e.target.value as ApiSource)}
              >
                <MenuItem value="trustpilot">Trustpilot</MenuItem>
                <MenuItem value="tripadvisor">Tripadvisor</MenuItem>
                <MenuItem value="google_play">Google Play (stub)</MenuItem>
                <MenuItem value="apple_app_store">App Store (stub)</MenuItem>
                <MenuItem value="manual">Manual (stub)</MenuItem>
              </Select>
            </FormControl>

            <TextField
              fullWidth
              label="Target URL / app identifier"
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              placeholder="e.g. mycompany or https://..."
            />
          </Stack>

          <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
            <TextField
              label="Item limit"
              type="number"
              value={itemLimit}
              onChange={(e) => setItemLimit(Number(e.target.value))}
              inputProps={{ min: 1, max: 500 }}
              sx={{ width: { xs: '100%', md: 200 } }}
            />

            <TextField
              fullWidth
              label="Focus keywords (optional)"
              value={focusKeywords}
              onChange={(e) => setFocusKeywords(e.target.value)}
              placeholder="e.g. pricing, login, crashes"
            />

            <FormControlLabel control={<Switch checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />} label="Use LLM" />
          </Stack>

          <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
            <FormControlLabel
              control={<Switch checked={onlyNegative} onChange={(e) => setOnlyNegative(e.target.checked)} />}
              label="Only negative"
            />
            <FormControlLabel
              control={<Switch checked={onlyRecent} onChange={(e) => setOnlyRecent(e.target.checked)} />}
              label="Only recent"
            />
            <TextField
              label="Min rating"
              type="number"
              value={rating}
              onChange={(e) => setRating(e.target.value === '' ? '' : Number(e.target.value))}
              sx={{ width: { xs: '100%', md: 160 } }}
            />
            <TextField
              label="Period days"
              type="number"
              value={periodDays}
              onChange={(e) => setPeriodDays(e.target.value === '' ? '' : Number(e.target.value))}
              sx={{ width: { xs: '100%', md: 160 } }}
            />
          </Stack>

          <Button variant="contained" size="large" onClick={onSubmit} disabled={!target || loading}>
            Fetch & Analyze Reviews
          </Button>

          <Typography variant="body2" color="text.secondary">
            Note: Filters are accepted by the API for UI compatibility; the current pipeline may not apply them yet.
          </Typography>
        </Stack>
      </CardContent>
    </Card>
  )
}
