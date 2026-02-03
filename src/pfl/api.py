from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Literal

logger = logging.getLogger("pfl.api")

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.db import (
    AnalyzedItemRow,
    JiraSimResultRow,
    NotificationSimResultRow,
    PrioritizedThemeRow,
    RawReviewRow,
    Run,
    UserStoryRow,
)
from pfl.pipeline.feedbackloop_run import FeedbackLoopRunner
from pfl.schemas import Severity


class ApiSource(str, Enum):
    trustpilot = "trustpilot"
    tripadvisor = "tripadvisor"
    google_play = "google_play"
    app_store = "app_store"
    manual = "manual"


class RunFilters(BaseModel):
    rating: float | None = None
    period_days: int | None = None
    only_negative: bool = False
    only_recent: bool = False


class CreateRunRequest(BaseModel):
    source: ApiSource
    target: str
    item_limit: int = Field(ge=1, le=500)
    filters: RunFilters = Field(default_factory=RunFilters)
    focus_keywords: str | None = None
    # Hard requirement: LLM is always ON for agents that require it.
    # UI must not expose a toggle.
    use_llm: bool = True


class CreateRunResponse(BaseModel):
    run_id: int


StepState = Literal["waiting", "running", "done", "failed"]
RunState = Literal["created", "running", "done", "failed"]


class StatusStep(BaseModel):
    index: int
    label: str
    state: StepState
    detail: str | None = None


class RunStatusResponse(BaseModel):
    run_id: int
    status: RunState
    percent: int
    steps: list[StatusStep]
    error: str | None = None

    # Optional debug/compat fields (safe to ignore in UI). Keep stable if present.
    counts: dict[str, int] | None = None


class RunSummaryResponse(BaseModel):
    run_id: int
    feedback_analyzed: int
    bugs_found: int
    features_requested: int
    critical_issues: int


@dataclass(frozen=True)
class ApiState:
    settings: Settings

    def engine(self):
        return create_engine(self.settings.database_url)


def to_jsonable(obj: Any):
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return obj


def make_jsonable(data: dict[str, Any]) -> dict[str, Any]:
    # deep-convert using json roundtrip
    return json.loads(json.dumps(data, default=to_jsonable))


def _infer_step_statuses(*, s: Session, run_id: int, item_limit: int | None) -> tuple[list[StatusStep], dict[str, int], int]:
    """Fast deterministic inference based on presence/counts of downstream tables.

    Notes:
    - Designed for frequent UI polling: a handful of COUNT(*) queries.
    - Without explicit progress events, we mark a step as "done" once it has output rows.
      Everything else remains "waiting".
    """

    # counts
    fetched = int(s.execute(select(func.count()).select_from(RawReviewRow).where(RawReviewRow.run_id == run_id)).scalar_one())
    analyzed = int(s.execute(select(func.count()).select_from(AnalyzedItemRow).where(AnalyzedItemRow.run_id == run_id)).scalar_one())
    themes = int(s.execute(select(func.count()).select_from(PrioritizedThemeRow).where(PrioritizedThemeRow.run_id == run_id)).scalar_one())
    stories = int(s.execute(select(func.count()).select_from(UserStoryRow).where(UserStoryRow.run_id == run_id)).scalar_one())
    tickets = int(s.execute(select(func.count()).select_from(JiraSimResultRow).where(JiraSimResultRow.run_id == run_id)).scalar_one())
    notif = int(
        s.execute(select(func.count()).select_from(NotificationSimResultRow).where(NotificationSimResultRow.run_id == run_id)).scalar_one()
    )

    counts = {
        "fetched": fetched,
        "analyzed": analyzed,
        "themes": themes,
        "stories": stories,
        "tickets": tickets,
        "notifications": notif,
    }

    def _step_state(done: bool) -> StepState:
        return "done" if done else "waiting"

    steps: list[StatusStep] = [
        StatusStep(index=1, label="Fetching reviews", state=_step_state(fetched > 0), detail=(None if item_limit is None else f"{min(fetched, item_limit)}/{item_limit}")),
        StatusStep(index=2, label="Analyzing feedback", state=_step_state(analyzed > 0), detail=(None if item_limit is None else f"{min(analyzed, item_limit)}/{item_limit}")),
        StatusStep(index=3, label="Prioritizing issues", state=_step_state(themes > 0), detail=f"{themes} themes"),
        StatusStep(index=4, label="Generating user stories", state=_step_state(stories > 0), detail=f"{stories}/{themes or 0}"),
        StatusStep(index=5, label="Creating Jira tickets (sim)", state=_step_state(tickets > 0), detail=("waiting" if tickets == 0 else f"{tickets}")),
        StatusStep(index=6, label="Creating notifications (sim)", state=_step_state(notif > 0), detail=("waiting" if notif == 0 else f"{notif}")),
    ]

    done_count = sum(1 for st in steps if st.state == "done")
    percent = int(round((done_count / 6) * 100))
    return steps, counts, percent


def create_app(settings: Settings | None = None) -> FastAPI:
    effective_settings = settings or Settings()
    state = ApiState(settings=effective_settings)

    app = FastAPI(title="Product Feedback Loop API", version="0.1.0")

    @app.middleware("http")
    async def _log_requests(request, call_next):  # type: ignore[no-untyped-def]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001
            dur_ms = int((time.perf_counter() - start) * 1000)
            logger.exception(
                "request failed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": dur_ms,
                },
            )
            raise

        dur_ms = int((time.perf_counter() - start) * 1000)
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": dur_ms,
            },
        )
        return response

    # Dev CORS: allow the Vite dev server to call the API.
    # Some setups use 127.0.0.1 instead of localhost, so allow both.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _run_pipeline_sync(*, run_id: int, source: str, target: str, item_limit: int, use_llm: bool):
        runner = FeedbackLoopRunner(settings=state.settings)
        logger.info(
            "pipeline start",
            extra={"run_id": run_id, "source": source, "target": target, "item_limit": item_limit, "use_llm": use_llm},
        )
        try:
            # Use asyncio.run in a background thread/task context.
            asyncio.run(
                runner.run_all(
                    run_id=run_id,
                    source=source,
                    target=target,
                    item_limit=item_limit,
                    use_llm=use_llm,
                    top_themes=int(state.settings.top_themes),
                )
            )
        except Exception:  # noqa: BLE001
            logger.exception("pipeline failed", extra={"run_id": run_id})
            raise
        finally:
            logger.info("pipeline end", extra={"run_id": run_id})

    @app.get("/api/health", include_in_schema=True)
    def health() -> dict[str, str]:
        # Keep the response shape stable for the UI health probe.
        return {"status": "ok"}

    # Compatibility: some clients probe `/api/runs` with GET as a reachability check.
    # The UI performs its own POST to create a run, so this is safe and minimal.
    @app.get("/api/runs")
    def list_runs() -> list[dict[str, Any]]:
        return []

    @app.post("/api/runs", response_model=CreateRunResponse)
    def create_run(req: CreateRunRequest, background: BackgroundTasks):
        logger.info("create_run", extra={"payload": req.model_dump()})

        # Note: filters/focus_keywords are accepted for UI compatibility.
        # The current pipeline doesn't apply these yet; they are persisted in runs.stats.
        runner = FeedbackLoopRunner(settings=state.settings)

        # Hard requirement: if LLM is required but not configured, fail clearly.
        if req.use_llm and not state.settings.openai_api_key:
            raise HTTPException(
                status_code=400,
                detail=("LLM is required but not configured. Set PFL_OPENAI_API_KEY (and restart the API)."),
            )

        try:
            run_id = runner.create_run(source=req.source.value, target=req.target, item_limit=req.item_limit)
        except Exception as e:  # noqa: BLE001
            logger.exception("create_run failed")
            raise HTTPException(status_code=400, detail=str(e)) from e

        # Persist request metadata for later inspection.
        # Use ORM assignment so SQLAlchemy JSON handling is applied correctly.
        with Session(state.engine()) as s, s.begin():
            run = s.get(Run, run_id)
            if not run:
                raise HTTPException(status_code=404, detail="run_id not found")

            stats_jsonable = make_jsonable({"request": req.model_dump()})
            run.stats = stats_jsonable

        background.add_task(
            _run_pipeline_sync,
            run_id=run_id,
            source=req.source.value,
            target=req.target,
            item_limit=req.item_limit,
            use_llm=req.use_llm,
        )
        return CreateRunResponse(run_id=run_id)

    @app.get("/api/runs/{run_id}/status", response_model=RunStatusResponse)
    def run_status(run_id: int):
        with Session(state.engine()) as s:
            run_row = s.get(Run, run_id)
            if not run_row:
                raise HTTPException(status_code=404, detail="run_id not found")

            stats = run_row.stats or {}
            req = (stats.get("request") or {}) if isinstance(stats, dict) else {}
            item_limit = req.get("item_limit") if isinstance(req, dict) else None
            item_limit_int = int(item_limit) if isinstance(item_limit, (int, float, str)) and str(item_limit).isdigit() else None

            steps, counts, percent = _infer_step_statuses(s=s, run_id=run_id, item_limit=item_limit_int)

            # Run-level status inference.
            if all(st.state == "done" for st in steps):
                status: RunState = "done"
            elif any(st.state == "done" for st in steps):
                status = "running"
            else:
                status = "created"

            return RunStatusResponse(
                run_id=run_id,
                status=status,
                percent=percent,
                steps=steps,
                error=None,
                counts=counts,
            )

    @app.get("/api/runs/{run_id}/summary", response_model=RunSummaryResponse)
    def run_summary(run_id: int):
        with Session(state.engine()) as s:
            if not s.get(Run, run_id):
                raise HTTPException(status_code=404, detail="run_id not found")

            feedback_analyzed = int(
                s.execute(select(func.count()).select_from(AnalyzedItemRow).where(AnalyzedItemRow.run_id == run_id)).scalar_one()
            )
            bugs_found = int(
                s.execute(
                    select(func.count()).select_from(AnalyzedItemRow).where(
                        (AnalyzedItemRow.run_id == run_id) & (AnalyzedItemRow.intent == "Bug")
                    )
                ).scalar_one()
            )
            features_requested = int(
                s.execute(
                    select(func.count()).select_from(AnalyzedItemRow).where(
                        (AnalyzedItemRow.run_id == run_id) & (AnalyzedItemRow.intent == "FeatureRequest")
                    )
                ).scalar_one()
            )
            critical_issues = int(
                s.execute(
                    select(func.count()).select_from(AnalyzedItemRow).where(
                        (AnalyzedItemRow.run_id == run_id) & (AnalyzedItemRow.severity == Severity.critical.value)
                    )
                ).scalar_one()
            )

            return RunSummaryResponse(
                run_id=run_id,
                feedback_analyzed=feedback_analyzed,
                bugs_found=bugs_found,
                features_requested=features_requested,
                critical_issues=critical_issues,
            )

    @app.get("/api/runs/{run_id}/prioritized-themes")
    def prioritized_themes(run_id: int) -> list[dict[str, Any]]:
        with Session(state.engine()) as s:
            if not s.get(Run, run_id):
                raise HTTPException(status_code=404, detail="run_id not found")

            rows = s.execute(
                select(
                    PrioritizedThemeRow.theme,
                    PrioritizedThemeRow.priority_score,
                    PrioritizedThemeRow.priority_bucket,
                    PrioritizedThemeRow.rationale,
                    PrioritizedThemeRow.evidence,
                )
                .where(PrioritizedThemeRow.run_id == run_id)
                .order_by(PrioritizedThemeRow.priority_score.desc())
            ).all()

            return [
                {
                    "theme": r.theme,
                    "priority_score": float(r.priority_score),
                    "priority_bucket": r.priority_bucket,
                    "rationale": r.rationale,
                    "evidence": r.evidence,
                }
                for r in rows
            ]

    @app.get("/api/runs/{run_id}/user-stories")
    def user_stories(run_id: int) -> list[dict[str, Any]]:
        with Session(state.engine()) as s:
            if not s.get(Run, run_id):
                raise HTTPException(status_code=404, detail="run_id not found")

            rows = s.execute(
                select(
                    UserStoryRow.theme,
                    UserStoryRow.title,
                    UserStoryRow.story,
                    UserStoryRow.acceptance_criteria,
                    UserStoryRow.edge_cases,
                    UserStoryRow.non_goals,
                    UserStoryRow.suggested_metrics,
                ).where(UserStoryRow.run_id == run_id)
            ).all()

            return [
                {
                    "theme": r.theme,
                    "title": r.title,
                    "story": r.story,
                    "acceptance_criteria": r.acceptance_criteria,
                    "edge_cases": r.edge_cases,
                    "non_goals": r.non_goals,
                    "suggested_metrics": r.suggested_metrics,
                }
                for r in rows
            ]

    @app.get("/api/runs/{run_id}/jira-sim-results")
    def jira_sim_results(run_id: int) -> list[dict[str, Any]]:
        with Session(state.engine()) as s:
            if not s.get(Run, run_id):
                raise HTTPException(status_code=404, detail="run_id not found")

            rows = s.execute(
                select(JiraSimResultRow.theme, JiraSimResultRow.issue_key, JiraSimResultRow.payload)
                .where(JiraSimResultRow.run_id == run_id)
                .order_by(JiraSimResultRow.created_at.asc())
            ).all()

            return [{"theme": r.theme, "issue_key": r.issue_key, "payload": r.payload} for r in rows]

    @app.get("/api/runs/{run_id}/notification-sim-results")
    def notification_sim_results(run_id: int) -> list[dict[str, Any]]:
        with Session(state.engine()) as s:
            if not s.get(Run, run_id):
                raise HTTPException(status_code=404, detail="run_id not found")

            rows = s.execute(
                select(
                    NotificationSimResultRow.status,
                    NotificationSimResultRow.critical_alert_preview,
                    NotificationSimResultRow.run_summary_preview,
                    NotificationSimResultRow.payload,
                )
                .where(NotificationSimResultRow.run_id == run_id)
                .order_by(NotificationSimResultRow.created_at.asc())
            ).all()

            return [
                {
                    "status": r.status,
                    "critical_alert_preview": r.critical_alert_preview,
                    "run_summary_preview": r.run_summary_preview,
                    "payload": r.payload,
                }
                for r in rows
            ]

    @app.get("/api/runs/{run_id}/themes/{theme}")
    def theme_detail(run_id: int, theme: str) -> dict[str, Any]:
        with Session(state.engine()) as s:
            if not s.get(Run, run_id):
                raise HTTPException(status_code=404, detail="run_id not found")

            items = s.execute(
                select(
                    AnalyzedItemRow.summary,
                    AnalyzedItemRow.key_points,
                    AnalyzedItemRow.intent,
                    AnalyzedItemRow.sentiment,
                    AnalyzedItemRow.severity,
                    AnalyzedItemRow.cleaned_text,
                )
                .where((AnalyzedItemRow.run_id == run_id) & (AnalyzedItemRow.theme == theme))
                .order_by(AnalyzedItemRow.id.asc())
                .limit(50)
            ).all()

            story = s.execute(
                select(
                    UserStoryRow.title,
                    UserStoryRow.story,
                    UserStoryRow.acceptance_criteria,
                )
                .where((UserStoryRow.run_id == run_id) & (UserStoryRow.theme == theme))
                .limit(1)
            ).first()

            ticket = s.execute(
                select(JiraSimResultRow.issue_key, JiraSimResultRow.payload)
                .where((JiraSimResultRow.run_id == run_id) & (JiraSimResultRow.theme == theme))
                .limit(1)
            ).first()

            sample_quotes = [i.cleaned_text[:240] for i in items[:5]]

            return {
                "run_id": run_id,
                "theme": theme,
                "items": [
                    {
                        "summary": i.summary,
                        "key_points": i.key_points,
                        "intent": i.intent,
                        "sentiment": i.sentiment,
                        "severity": i.severity,
                        "cleaned_text": i.cleaned_text,
                    }
                    for i in items
                ],
                "sample_quotes": sample_quotes,
                "related_story": (
                    None
                    if not story
                    else {
                        "title": story.title,
                        "story": story.story,
                        "acceptance_criteria": story.acceptance_criteria,
                    }
                ),
                "related_ticket": None if not ticket else {"issue_key": ticket.issue_key, "payload": ticket.payload},
            }

    return app


app = create_app()
