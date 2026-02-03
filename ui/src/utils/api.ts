const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "http://localhost:8000"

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
}

export class ApiError extends Error {
  debug: ApiDebugInfo

  constructor(message: string, debug: ApiDebugInfo) {
    super(message)
    this.name = 'ApiError'
    this.debug = debug
  }
}

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${mustBaseUrl()}${path}`
  const method = (init?.method ?? 'GET').toUpperCase()

  let requestBody: unknown | undefined
  try {
    requestBody = init?.body ? JSON.parse(String(init.body)) : undefined
  } catch {
    requestBody = init?.body
  }

  // Dev logging (helps diagnose wrong base URL / CORS / network failures)
  // eslint-disable-next-line no-console
  console.info('[api]', method, url, requestBody ?? '')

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
    // Network / CORS / connection refused
    const msg = e instanceof Error ? e.message : String(e)
    // eslint-disable-next-line no-console
    console.error('[api] network error', { method, url, requestBody, error: msg })
    throw new ApiError(`Cannot reach API at ${mustBaseUrl()} (network/CORS error)`, {
      url,
      method,
      requestBody,
      responseText: msg,
    })
  }

  const responseText = await res.text().catch(() => '')

  if (!res.ok) {
    // eslint-disable-next-line no-console
    console.error('[api] http error', { method, url, requestBody, status: res.status, responseText })
    throw new ApiError(`HTTP ${res.status}: ${responseText || res.statusText}`, {
      url,
      method,
      requestBody,
      status: res.status,
      responseText,
    })
  }

  try {
    return (responseText ? (JSON.parse(responseText) as T) : (undefined as T))
  } catch {
    // eslint-disable-next-line no-console
    console.warn('[api] non-json response', { method, url, status: res.status, responseText })
    return responseText as unknown as T
  }
}

export type CreateRunPayload = {
  source: 'trustpilot' | 'tripadvisor' | 'google_play' | 'app_store' | 'manual'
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
