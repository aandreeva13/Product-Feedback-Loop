# Implementation TODOs: LangGraph 6-agent pipeline

These are implementation-ready tasks for Code mode.

## Dependencies

- [ ] Add LangGraph + LangChain OpenAI deps to [`pyproject.toml`](pyproject.toml:1)
- [ ] `pip install -e .` and ensure imports resolve

## Configuration

- [ ] Extend settings in [`src/pfl/config.py`](src/pfl/config.py:1) for OpenAI:
  - `PFL_OPENAI_API_KEY`
  - `PFL_OPENAI_MODEL`
  - optional `PFL_OPENAI_TEMPERATURE`
- [ ] Update [`.env.example`](.env.example:1) with new env vars

## Database schema

- [ ] Add DB models in [`src/pfl/db.py`](src/pfl/db.py:1):
  - `JiraSimResultRow` table (run_id FK optional, theme, issue_key, payload JSON, created_at)
  - `NotificationSimResultRow` table (run_id FK optional, critical_alert_preview, run_summary_preview, payload JSON)
- [ ] Add Alembic migrations (create new revision + upgrade/downgrade)

## LLM client wrapper

- [ ] Create [`src/pfl/llm/client.py`](src/pfl/llm/client.py:1) that returns a configured `ChatOpenAI` model from settings
- [ ] Decide output format strategy: JSON schema prompting + Pydantic validation + retries

## LangGraph shared state

- [ ] Create [`src/pfl/agents/state.py`](src/pfl/agents/state.py:1) defining the graph state keys:
  - `raw_reviews: list[RawReview]`
  - `analyzed_items: list[AnalyzedItem]`
  - `theme_groups: list[ThemeGroup]`
  - `prioritized: list[PrioritizedItem]`
  - `user_stories: list[UserStory]`
  - `jira_results: list[JiraSimResult]`
  - `notification: NotificationSimResult | None`
  - `errors: list[str]` / `trace: list[dict]`

## Agent nodes (6)

- [ ] Implement Analyze node in [`src/pfl/agents/nodes/analyze.py`](src/pfl/agents/nodes/analyze.py:1)
  - Prompt: extract `intent/sentiment/severity/theme` + summary/key points per review
  - Persist `AnalyzedItemRow`
- [ ] Implement Group node in [`src/pfl/agents/nodes/group.py`](src/pfl/agents/nodes/group.py:1)
  - Deterministic grouping by `AnalyzedItem.theme` (no LLM) for first version
- [ ] Implement Prioritize node in [`src/pfl/agents/nodes/prioritize.py`](src/pfl/agents/nodes/prioritize.py:1)
  - LLM: score themes using volume, severity, sentiment; output `PrioritizedItem`
  - Persist `PrioritizedThemeRow`
- [ ] Implement Story node in [`src/pfl/agents/nodes/story.py`](src/pfl/agents/nodes/story.py:1)
  - LLM: generate story + AC + edge cases per prioritized theme
  - Persist `UserStoryRow`
- [ ] Implement Jira sim node in [`src/pfl/agents/nodes/jira_sim.py`](src/pfl/agents/nodes/jira_sim.py:1)
  - Deterministic: create `issue_key` like `PFL-<run_id>-<n>` and payload
  - Persist `JiraSimResultRow`
- [ ] Implement Slack sim node in [`src/pfl/agents/nodes/notify_sim.py`](src/pfl/agents/nodes/notify_sim.py:1)
  - Deterministic templates; highlight P0/P1
  - Persist `NotificationSimResultRow`

## Graph wiring

- [ ] Implement [`src/pfl/agents/graph.py`](src/pfl/agents/graph.py:1) with LangGraph `StateGraph`:
  - entry: analyze
  - then: group -> prioritize -> story -> jira_sim -> notify_sim
  - return final state

## Orchestration + CLI

- [ ] Create [`src/pfl/pipeline/run_graph.py`](src/pfl/pipeline/run_graph.py:1):
  - load raw reviews for a given run/target
  - invoke LangGraph
  - return structured outputs
- [ ] Extend CLI in [`src/pfl/cli.py`](src/pfl/cli.py:1):
  - new command `run-pipeline` that optionally calls collect first, then runs graph

## Tests

- [ ] Add tests using a fake LLM to validate:
  - analyze node produces valid `AnalyzedItem` list
  - prioritize/story nodes validate JSON output against schemas
  - graph executes end-to-end with canned LLM responses

## Docs

- [ ] Update [`README.md`](README.md:1) with:
  - new deps
  - new CLI command
  - explanation of the 6 agents and persistence tables
