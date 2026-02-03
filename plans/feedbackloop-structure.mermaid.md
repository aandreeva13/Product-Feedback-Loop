flowchart TD
  %% =========================
  %% Product Feedback Loop (PFL)
  %% End-to-end structure + data flow
  %% =========================

  CLI["CLI: `python -m pfl.cli run ...`\n[`pfl.cli.run()`](src/pfl/cli.py:47)"]
  Settings["Settings (env)\n[`Settings`](src/pfl/config.py:7)"]

  subgraph Orchestration["Orchestration"]
    Runner["FeedbackLoopRunner\n[`FeedbackLoopRunner.run_all()`](src/pfl/pipeline/feedbackloop_run.py:41)"]
    CreateRun["Create run row\n[`FeedbackLoopRunner.create_run()`](src/pfl/pipeline/feedbackloop_run.py:24)"]
  end

  subgraph Connectors["Connectors (Agent 0 input)"]
    Tavily["Tavily Web Search\n[`TavilyClient`](src/pfl/connectors/tavily_client.py:1)"]
    TP["Trustpilot\n[`TrustpilotConnector`](src/pfl/connectors/trustpilot.py:1)"]
    TA["Tripadvisor\n[`TripadvisorConnector`](src/pfl/connectors/tripadvisor.py:1)"]
  end

  subgraph Agents["Pipeline Agents"]
    A0["Agent 0: Collector\n[`Agent0Collector.collect()`](src/pfl/pipeline/agent0_collector.py:24)"]
    A1["Agent 1: Feedback Analyst\n[`FeedbackAnalyst.analyze_run()`](src/pfl/pipeline/agent1_feedback_analyst.py:1)"]
    LLM["LLM (optional)\n[`LlmClient.chat_json()`](src/pfl/connectors/llm_client.py:34)\nStrict JSON + retries\nFallback heuristics"]
    A2["Agent 2: Prioritizer\n[`Prioritizer.prioritize_run()`](src/pfl/pipeline/agent2_prioritizer.py:31)"]
    A3["Agent 3: User Story Generator\n[`UserStoryGenerator.generate_for_run()`](src/pfl/pipeline/agent3_user_story_generator.py:1)"]
    A4["Agent 4: Jira Simulation\n[`JiraSimAgent.simulate_for_run()`](src/pfl/pipeline/agent4_jira_sim.py:19)\nNever calls Jira"]
    A5["Agent 5: Notification Simulation\n[`NotificationSimAgent.simulate_for_run()`](src/pfl/pipeline/agent5_notification_sim.py:19)\nNever calls Slack/Teams/Email"]
  end

  subgraph DB["Database tables (SQLAlchemy models)"]
    Runs[("runs\n[`Run`](src/pfl/db.py:21)")]
    Raw[("raw_reviews\n[`RawReviewRow`](src/pfl/db.py:34)")]
    Analyzed[("analyzed_items\n[`AnalyzedItemRow`](src/pfl/db.py:63)")]
    Prior[("prioritized_themes\n[`PrioritizedThemeRow`](src/pfl/db.py:86)")]
    Stories[("user_stories\n[`UserStoryRow`](src/pfl/db.py:100)")]
    Jira[("jira_sim_results\n[`JiraSimResultRow`](src/pfl/db.py:117)")]
    Notif[("notification_sim_results\n[`NotificationSimResultRow`](src/pfl/db.py:132)")]
  end

  %% ===== Entry / orchestration =====
  CLI --> Settings
  CLI --> CreateRun
  Settings --> Runner
  CreateRun --> Runs
  CreateRun --> Runner

  %% ===== Agent 0: collection =====
  Runner --> A0
  Settings --> A0
  A0 --> Tavily
  Tavily --> TP
  Tavily --> TA
  A0 --> Raw

  %% ===== Agent 1: analysis =====
  Runner --> A1
  A1 --> Raw
  A1 --> LLM
  A1 --> Analyzed

  %% ===== Agent 2: prioritization =====
  Runner --> A2
  A2 --> Analyzed
  A2 --> Prior

  %% ===== Agent 3: story generation =====
  Runner --> A3
  A3 --> Prior
  A3 --> LLM
  A3 --> Stories

  %% ===== Agent 4: jira sim =====
  Runner --> A4
  A4 --> Stories
  A4 --> Jira

  %% ===== Agent 5: notify sim =====
  Runner --> A5
  A5 --> Analyzed
  A5 --> Prior
  A5 --> Jira
  A5 --> Notif

  %% ===== Notes =====
  classDef sim fill:#f8f8ff,stroke:#888,stroke-width:1px;
  class A4,A5 sim;
```
