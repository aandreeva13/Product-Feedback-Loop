# LangGraph 6-agent pipeline plan (PFL)

## What happened to the 6 agents

They are not implemented in this repo yet.

- The repo currently implements only **collection + persistence** via [`src/pfl/pipeline/collector.py`](src/pfl/pipeline/collector.py:1) and the web connectors.
- The **6-agent pipeline** is only described conceptually in [`src/pfl/__init__.py`](src/pfl/__init__.py:1) and partially anticipated via schemas in [`src/pfl/schemas.py`](src/pfl/schemas.py:1) and tables in [`src/pfl/db.py`](src/pfl/db.py:1).
- There is no agent framework (no LangGraph/LangChain/AutoGen deps in [`pyproject.toml`](pyproject.toml:1)).

This plan adds a real **LangGraph shared-state graph** with 6 nodes: themes/sentiment analysis, grouping, prioritization, story generation, Jira simulation, Slack simulation.

---

## Target architecture

### New pipeline modules

Proposed package layout:

- [`src/pfl/llm/client.py`](src/pfl/llm/client.py:1) — build a LangChain chat model (OpenAI) from settings
- [`src/pfl/agents/state.py`](src/pfl/agents/state.py:1) — LangGraph state model (TypedDict/Pydantic)
- [`src/pfl/agents/nodes/analyze.py`](src/pfl/agents/nodes/analyze.py:1) — Agent 1: analyze reviews to `AnalyzedItem`
- [`src/pfl/agents/nodes/group.py`](src/pfl/agents/nodes/group.py:1) — Agent 2: group into `ThemeGroup`
- [`src/pfl/agents/nodes/prioritize.py`](src/pfl/agents/nodes/prioritize.py:1) — Agent 3: prioritize themes -> `PrioritizedItem`
- [`src/pfl/agents/nodes/story.py`](src/pfl/agents/nodes/story.py:1) — Agent 4: generate `UserStory` per prioritized theme
- [`src/pfl/agents/nodes/jira_sim.py`](src/pfl/agents/nodes/jira_sim.py:1) — Agent 5: simulate Jira payload + key -> `JiraSimResult`
- [`src/pfl/agents/nodes/notify_sim.py`](src/pfl/agents/nodes/notify_sim.py:1) — Agent 6: simulate Slack notifications -> `NotificationSimResult`
- [`src/pfl/agents/graph.py`](src/pfl/agents/graph.py:1) — wires nodes into a LangGraph `StateGraph`
- [`src/pfl/pipeline/run_graph.py`](src/pfl/pipeline/run_graph.py:1) — orchestration entrypoint used by CLI

### Data flow + persistence points

- Input comes from DB `raw_reviews` (already present) or from collector output.
- Persist after each major stage so reruns can resume:
  - `analyzed_items` after analyze
  - `prioritized_themes` after prioritize
  - `user_stories` after story
  - For Jira/Slack sims: either create new tables or store into `runs.stats` JSON first (decision in TODOs)

### Mermaid graph (shared-state)

```mermaid
flowchart TD
  A[Collect raw reviews] --> B[Analyze agent]
  B --> C[Group agent]
  C --> D[Prioritize agent]
  D --> E[User story agent]
  E --> F[Jira sim agent]
  F --> G[Slack sim agent]
```

---

## Agent role contracts (mapped to existing schemas)

Agent 1 (Analyze)
- Input: list of `RawReview` from DB
- Output: list of `AnalyzedItem` ([`src/pfl/schemas.py`](src/pfl/schemas.py:56))
- Persist: `AnalyzedItemRow` ([`src/pfl/db.py`](src/pfl/db.py:52))

Agent 2 (Group)
- Input: list of `AnalyzedItem`
- Output: list of `ThemeGroup` ([`src/pfl/schemas.py`](src/pfl/schemas.py:71))
- Persist: optional (can be derived), likely not stored initially

Agent 3 (Prioritize)
- Input: list of `ThemeGroup`
- Output: list of `PrioritizedItem` ([`src/pfl/schemas.py`](src/pfl/schemas.py:83))
- Persist: `PrioritizedThemeRow` ([`src/pfl/db.py`](src/pfl/db.py:71))

Agent 4 (User story)
- Input: `PrioritizedItem` list
- Output: list of `UserStory` ([`src/pfl/schemas.py`](src/pfl/schemas.py:94))
- Persist: `UserStoryRow` ([`src/pfl/db.py`](src/pfl/db.py:83))

Agent 5 (Jira simulation)
- Input: list of `UserStory`
- Output: list of `JiraSimResult` ([`src/pfl/schemas.py`](src/pfl/schemas.py:104))
- Persist: decision needed (new `jira_sim_results` table vs embed in `runs.stats`)

Agent 6 (Slack simulation)
- Input: run summary + critical items
- Output: `NotificationSimResult` ([`src/pfl/schemas.py`](src/pfl/schemas.py:110))
- Persist: decision needed (new table vs embed in `runs.stats`)

---

## Required dependencies

Add to [`pyproject.toml`](pyproject.toml:1):

- `langgraph`
- `langchain-core`
- `langchain-openai`
- `openai`

Optionally:
- `tiktoken` (token counting)

---

## Settings / env vars

Extend [`src/pfl/config.py`](src/pfl/config.py:1) to support:

- `PFL_OPENAI_API_KEY` (or reuse `PFL_LLM_API_KEY`, but pick one canonical name)
- `PFL_OPENAI_MODEL` (default e.g. gpt-4o-mini)
- `PFL_AGENT_TEMPERATURE` (optional)
- `PFL_MAX_REVIEWS_PER_RUN` (optional)

Also decide whether to keep existing:
- `PFL_LLM_API_KEY`, `PFL_LLM_MODEL`, `PFL_LLM_BASE_URL`

---

## CLI changes

Add a new command in [`src/pfl/cli.py`](src/pfl/cli.py:1):

- `python -m pfl.cli run-pipeline trustpilot "mycompany" --limit 50`

Behavior:
1) runs collect (existing)
2) loads raw reviews for the run
3) executes LangGraph
4) prints/persists outputs

---

## Test strategy

- Unit tests for:
  - state transitions (graph node input/output keys)
  - schema validation of model outputs
  - deterministic Jira/Slack simulators (no network)
- Integration test with fake LLM:
  - use LangChain `FakeListChatModel` to return canned JSON for each node

---

## Open decisions (need your preference)

1) Persistence for Jira/Slack simulation results:
   - new tables, or store into `runs.stats` JSON
2) Error handling:
   - strict fail on invalid JSON vs retry with self-correction prompt
3) Concurrency:
   - analyze reviews in parallel batches or sequential for first version
