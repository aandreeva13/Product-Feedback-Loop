const API_BASE_URL = import.meta.env.VITE_API_BASE_URL as string | undefined

function mustBaseUrl() {
  if (!API_BASE_URL) throw new Error('VITE_API_BASE_URL is not set')
  return API_BASE_URL
}

type ApiDebugInfo = {
  url: string
  method: string
  requestBody?: unknown
  status?: number
  responseText?: string
  contentType?: string
}

export class ApiError extends Error {
  debug: ApiDebugInfo

  constructor(message: string, debug: ApiDebugInfo) {
    super(message)
    this.name = 'ApiError'
    this.debug = debug
  }
}

function shouldDebugLog() {
  // Always log in dev; optionally enable in prod via VITE_API_DEBUG=true
  return Boolean(import.meta.env.DEV) || String(import.meta.env.VITE_API_DEBUG ?? '').toLowerCase() === 'true'
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${mustBaseUrl()}${path}`
  const method = (init?.method ?? 'GET').toUpperCase()

  let requestBody: unknown | undefined
  try {
    requestBody = init?.body ? JSON.parse(String(init.body)) : undefined
  } catch {
    requestBody = init?.body
  }

  let res: Response
  try {
    res = await fetch(url, {
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers ?? {}),
      },
      ...init,
    })
  } catch (e) {
    // Only treat thrown errors as network/CORS.
    const msg = e instanceof Error ? e.message : String(e)
    if (shouldDebugLog()) {
      // eslint-disable-next-line no-console
      console.error('[apiFetch] network error', { method, url, error: msg })
    }
    throw new ApiError('network/CORS error', { url, method, requestBody, responseText: msg })
  }

  const contentType = res.headers.get('content-type') ?? undefined
  const responseText = await res.text().catch(() => '')

  if (shouldDebugLog()) {
    // eslint-disable-next-line no-console
    console.info('[apiFetch] response', { method, url, status: res.status, contentType, responseText })
  }

  if (!res.ok) {
    if (shouldDebugLog()) {
      // eslint-disable-next-line no-console
      console.error('[apiFetch] http error', { method, url, status: res.status, contentType, responseText })
    }
    throw new ApiError(`HTTP ${res.status}`, {
      url,
      method,
      requestBody,
      status: res.status,
      contentType,
      responseText,
    })
  }

  // If backend accidentally returns HTML, surface it clearly.
  const looksLikeHtml = /^\s*</.test(responseText) && /<html|<!doctype html/i.test(responseText)
  if (looksLikeHtml) {
    if (shouldDebugLog()) {
      // eslint-disable-next-line no-console
      console.error('[apiFetch] unexpected html response', { method, url, status: res.status, contentType, responseText })
    }
    throw new ApiError('unexpected HTML response', {
      url,
      method,
      requestBody,
      status: res.status,
      contentType,
      responseText,
    })
  }

  try {
    return (responseText ? (JSON.parse(responseText) as T) : (undefined as T))
  } catch {
    if (shouldDebugLog()) {
      // eslint-disable-next-line no-console
      console.warn('[apiFetch] non-json response', { method, url, status: res.status, contentType, responseText })
    }
    throw new ApiError('non-JSON response body', {
      url,
      method,
      requestBody,
      status: res.status,
      contentType,
      responseText,
    })
  }
}

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  return apiFetch<T>(path, init)
}

export async function apiSmokeTest(): Promise<{ ok: boolean; failures: ApiDebugInfo[] }> {
  const failures: ApiDebugInfo[] = []

  const checks: Array<{ method: string; path: string; body?: unknown; allowHttpError?: boolean }> = [
    { method: 'GET', path: '/api/health' },
    // Intentionally send invalid payload; FastAPI returns 422 JSON.
    // This should not fail the smoke test as long as it's JSON (not HTML/404).
    { method: 'POST', path: '/api/runs', body: { bad: true }, allowHttpError: true },
  ]

  for (const c of checks) {
    try {
      await apiFetch(c.path, {
        method: c.method,
        body: c.body ? JSON.stringify(c.body) : undefined,
      })
    } catch (e) {
      if (e instanceof ApiError) {
        // If we explicitly allow HTTP error (e.g., 422), treat as pass as long as we got a real JSON body.
        if (c.allowHttpError && typeof e.debug?.status === 'number' && (e.debug.responseText ?? '').trim().startsWith('{')) {
          continue
        }
        failures.push(e.debug)
      } else {
        failures.push({ url: `${mustBaseUrl()}${c.path}`, method: c.method, responseText: String(e) })
      }
    }
  }

  const ok = failures.length === 0
  if (!ok && shouldDebugLog()) {
    // eslint-disable-next-line no-console
    console.error('[apiSmokeTest] failures', failures)
  }
  return { ok, failures }
}

export type CreateRunPayload = {
  source: 'trustpilot' | 'tripadvisor' | 'google_play' | 'apple_app_store' | 'manual'
  target: string
  item_limit: number
  filters: {
    rating: number | null
    period_days: number | null
    only_negative: boolean
    only_recent: boolean
  }
  focus_keywords: string | null
  // Hard requirement: UI must not expose this; it's always ON.
  use_llm: true
}

export type CreateRunResponse = { run_id: number }

export type RunStatusResponse = {
  run_id: number
  status: 'created' | 'running' | 'done' | 'failed'
  percent: number
  steps: { index: number; label: string; state: 'waiting' | 'running' | 'done' | 'failed'; detail?: string | null }[]
  error: string | null
  // optional debug/compat
  counts?: { fetched: number; analyzed: number; themes: number; stories: number; tickets: number; notifications?: number }
}

export type RunSummaryResponse = {
  run_id: number
  feedback_analyzed: number
  bugs_found: number
  features_requested: number
  critical_issues: number
}

export type PrioritizedTheme = {
  theme: string
  priority_score: number
  priority_bucket: string
  rationale: string
  evidence: Record<string, unknown>
}

export type UserStory = {
  theme: string
  title: string
  story: string
  acceptance_criteria: string[]
  edge_cases: string[]
  non_goals: string[]
  suggested_metrics: string[]
}

export type JiraSim = { theme: string; issue_key: string; payload: Record<string, unknown> }

export type NotificationSim = {
  status: string
  critical_alert_preview: string | null
  run_summary_preview: string | null
  payload: Record<string, unknown>
}

export type ThemeDetail = {
  run_id: number
  theme: string
  items: {
    summary: string
    key_points: unknown
    intent: string
    sentiment: string
    severity: string
    cleaned_text: string
  }[]
  sample_quotes: string[]
  related_story: null | { title: string; story: string; acceptance_criteria: string[] }
  related_ticket: null | { issue_key: string; payload: Record<string, unknown> }
}

export type RawReview = {
  id: number
  run_id: number
  source: string
  source_ref: string
  url: string | null
  author: string | null
  title: string | null
  body: string
  rating: number | null
  language: string | null
  created_at: string | null
  collected_at: string
  raw: Record<string, unknown>
}

export type AnalyzedItem = {
  id: number
  run_id: number
  source_review_id: number
  raw_source: string
  raw_source_ref: string
  cleaned_text: string
  summary: string
  key_points: unknown
  intent: string
  sentiment: string
  severity: string
  theme: string
}

export const api = {
  // Health endpoint used by the UI to verify backend reachability.
  health: () => http<{ status: string }>(`/api/health`),

  createRun: (payload: CreateRunPayload) =>
    http<CreateRunResponse>(`/api/runs`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getRunStatus: (runId: number) => http<RunStatusResponse>(`/api/runs/${runId}/status`),

  getRunSummary: (runId: number) => http<RunSummaryResponse>(`/api/runs/${runId}/summary`),

  getRawReviews: (runId: number) => http<RawReview[]>(`/api/runs/${runId}/raw-reviews`),

  getAnalyzedItems: (runId: number) => http<AnalyzedItem[]>(`/api/runs/${runId}/analyzed-items`),

  getPrioritizedThemes: (runId: number) => http<PrioritizedTheme[]>(`/api/runs/${runId}/prioritized-themes`),

  getUserStories: (runId: number) => http<UserStory[]>(`/api/runs/${runId}/user-stories`),

  getJiraSimResults: (runId: number) => http<JiraSim[]>(`/api/runs/${runId}/jira-sim-results`),

  getNotificationSimResults: (runId: number) => http<NotificationSim[]>(`/api/runs/${runId}/notification-sim-results`),

  getThemeDetail: (runId: number, theme: string) => http<ThemeDetail>(`/api/runs/${runId}/themes/${encodeURIComponent(theme)}`),

  // MVP export for the current run
  exportRunJson: async (runId: number) => {
    const [summary, themes, stories, jira, notif] = await Promise.all([
      api.getRunSummary(runId),
      api.getPrioritizedThemes(runId),
      api.getUserStories(runId),
      api.getJiraSimResults(runId),
      api.getNotificationSimResults(runId),
    ])

    return {
      run_id: runId,
      exported_at: new Date().toISOString(),
      summary,
      prioritized_themes: themes,
      user_stories: stories,
      jira_sim_results: jira,
      notification_sim_results: notif,
    }
  },
}
