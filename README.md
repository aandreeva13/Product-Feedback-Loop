# Product Feedback Loop

Multi-agent pipeline to collect product reviews/feedback, analyze + cluster themes, prioritize, generate user stories, then simulate Jira ticket creation and Slack-style notifications.

## Stack

- Python 3.12
- Tavily API (web discovery/extraction)
- LLM API (for analysis + story generation)
- Postgres (persistence)

## Quick start

1) Create and activate a virtualenv, then install deps.

2) Configure environment variables (Windows PowerShell)

`PFL_DATABASE_URL` is required.

```powershell
# Required
$env:PFL_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/pfl"

# Tavily (required if you use web sources)
$env:PFL_TAVILY_API_KEY = "..."

# Pipeline flags (optional)
$env:PFL_USE_LLM = "false"   # true|false
$env:PFL_TOP_THEMES = "5"    # default 5
$env:PFL_ITEM_LIMIT = "10"   # default 10

# LLM provider keys (optional unless PFL_USE_LLM=true)
# Choose ONE:
$env:PFL_OPENAI_API_KEY = "..."
$env:PFL_OPENAI_MODEL = "gpt-4o-mini"   # optional

# OR
$env:PFL_ANTHROPIC_API_KEY = "..."
$env:PFL_ANTHROPIC_MODEL = "claude-3-5-sonnet-latest"  # optional

# Optional: OpenAI-compatible gateway
$env:PFL_LLM_BASE_URL = ""  # e.g. https://my-gateway.example
```

Alternatively, for local dev you can copy `.env.example` to `.env` and use a runner that loads it.

3) Install dependencies:

```bash
python -m pip install -e .
```

## Local UI + API (FastAPI + React)

### Start the API

Requires `PFL_DATABASE_URL` (and for web sources, `PFL_TAVILY_API_KEY`).

Run:

- [`python -m pfl`](src/pfl/__main__.py:1)

API base URL:

- `http://localhost:8000`

### Start the UI

Run:

- `cd ui && npm run dev`

UI URL:

- `http://localhost:5173`

### CORS

The API enables CORS for `http://localhost:5173` in [`create_app()`](src/pfl/api.py:121).

## CLI

Collect reviews (currently uses Tavily search and stores raw extracted text):

```bash
python -m pfl.cli collect trustpilot "mycompany" --limit 10
python -m pfl.cli collect tripadvisor "some hotel" --limit 10
```

## Notes

- Trustpilot/Tripadvisor content is heavily protected; Tavily raw extraction is treated as a best-effort input and stored as the review body.
- Google Play / Apple App Store connectors are not implemented yet.
