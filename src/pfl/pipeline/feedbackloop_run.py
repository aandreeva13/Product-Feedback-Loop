from __future__ import annotations

import asyncio

from dataclasses import dataclass

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.connectors.apple_app_store import AppleAppStoreConnector
from pfl.connectors.google_play import GooglePlayConnector
from pfl.connectors.tavily_client import TavilyClient
from pfl.connectors.trustpilot import TrustpilotConnector
from pfl.connectors.tripadvisor import TripadvisorConnector
from pfl.db import (
    AnalyzedItemRow,
    JiraSimResultRow,
    NotificationSimResultRow,
    PrioritizedThemeRow,
    RawReviewRow,
    UserStoryRow,
)
from pfl.pipeline.agent0_collector import Agent0Collector
from pfl.pipeline.agent1_feedback_analyst import FeedbackAnalyst
from pfl.pipeline.agent2_prioritizer import Prioritizer
from pfl.pipeline.agent3_user_story_generator import UserStoryGenerator
from pfl.pipeline.agent4_jira_sim import JiraSimAgent
from pfl.pipeline.agent5_notification_sim import NotificationSimAgent
from pfl.pipeline.timing import StageTimer
from pfl.schemas import Source


@dataclass(frozen=True)
class FeedbackLoopRunner:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    def create_run(self, *, source: str, target: str, item_limit: int) -> int:
        """Create a run row and return its id."""

        engine = self._engine()
        with Session(engine) as s, s.begin():
            run_id = s.execute(
                text(
                    """
                    insert into runs(source, target, "limit", created_at, stats)
                    values (:source, :target, :item_limit, now(), '{}'::json)
                    returning id
                    """
                ),
                {"source": source, "target": target, "item_limit": item_limit},
            ).scalar_one()
            return int(run_id)

    async def run_all(
        self,
        *,
        run_id: int,
        source: str,
        target: str,
        item_limit: int,
        use_llm: bool = False,
        top_themes: int = 5,
    ) -> dict:
        """Execute Agent 0 -> 5 for the given run_id."""

        run_timer = StageTimer.start(prefix="run", run_id=run_id)

        if not self.settings.tavily_api_key:
            raise ValueError("PFL_TAVILY_API_KEY must be set for web sources")

        src = Source(source)
        tavily = TavilyClient(api_key=self.settings.tavily_api_key)
        if src == Source.trustpilot:
            connector = TrustpilotConnector(tavily)
        elif src == Source.tripadvisor:
            connector = TripadvisorConnector(tavily)
        elif src == Source.google_play:
            connector = GooglePlayConnector(tavily=tavily)
        elif src == Source.apple_app_store:
            connector = AppleAppStoreConnector(tavily=tavily)
        else:
            raise ValueError(f"Unsupported source: {source}")

        try:
            agent0 = Agent0Collector(settings=self.settings, connector=connector)
            collect_stats = await agent0.collect(run_id=run_id, source=source, target=target, limit=item_limit)

            analyst = FeedbackAnalyst(settings=self.settings)
            inserted_analyzed = await analyst.analyze_run(run_id=run_id, use_llm=use_llm)

            prioritizer = Prioritizer(settings=self.settings)
            prioritized = prioritizer.prioritize_run(run_id=run_id, top_n=top_themes)

            story_gen = UserStoryGenerator(settings=self.settings)
            inserted_stories = await story_gen.generate_for_run(run_id=run_id, top_n=top_themes, use_llm=use_llm)

            jira = JiraSimAgent(settings=self.settings)
            inserted_jira = jira.simulate_for_run(run_id=run_id)

            notif = NotificationSimAgent(settings=self.settings)
            inserted_notif = notif.simulate_for_run(run_id=run_id)

            # Final run summary (counts per table) when run completes.
            engine = self._engine()
            with Session(engine) as s:
                raw_cnt = s.query(RawReviewRow).filter(RawReviewRow.run_id == run_id).count()
                analyzed_cnt = s.query(AnalyzedItemRow).filter(AnalyzedItemRow.run_id == run_id).count()
                themes_cnt = s.query(PrioritizedThemeRow).filter(PrioritizedThemeRow.run_id == run_id).count()
                stories_cnt = s.query(UserStoryRow).filter(UserStoryRow.run_id == run_id).count()
                jira_cnt = s.query(JiraSimResultRow).filter(JiraSimResultRow.run_id == run_id).count()
                notif_cnt = s.query(NotificationSimResultRow).filter(NotificationSimResultRow.run_id == run_id).count()

            run_timer.done(
                raw_reviews=raw_cnt,
                analyzed_items=analyzed_cnt,
                prioritized_themes=themes_cnt,
                user_stories=stories_cnt,
                jira_sim_results=jira_cnt,
                notification_sim_results=notif_cnt,
            )

            return {
                "run_id": run_id,
                "collect": collect_stats,
                "analyzed_items_inserted": inserted_analyzed,
                "prioritized_themes": prioritized,
                "user_stories_inserted": inserted_stories,
                "jira_sim_results_inserted": inserted_jira,
                "notification_sim_results_inserted": inserted_notif,
            }
        except Exception as e:
            run_timer.failed(error=e)
            raise


def run_feedbackloop_sync(
    *,
    settings: Settings,
    source: str,
    target: str,
    item_limit: int | None = None,
    use_llm: bool | None = None,
    top_themes: int | None = None,
) -> dict:
    runner = FeedbackLoopRunner(settings=settings)

    effective_item_limit = int(item_limit) if item_limit is not None else int(settings.item_limit)
    effective_use_llm = bool(use_llm) if use_llm is not None else bool(settings.use_llm)
    effective_top_themes = int(top_themes) if top_themes is not None else int(settings.top_themes)

    run_id = runner.create_run(source=source, target=target, item_limit=effective_item_limit)
    return asyncio.run(
        runner.run_all(
            run_id=run_id,
            source=source,
            target=target,
            item_limit=effective_item_limit,
            use_llm=effective_use_llm,
            top_themes=effective_top_themes,
        )
    )
