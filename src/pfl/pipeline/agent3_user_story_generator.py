from __future__ import annotations

import time
from dataclasses import dataclass

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.connectors.llm_client import LlmClient
from pfl.db import PrioritizedThemeRow, UserStoryRow
from pfl.pipeline.timing import StageTimer
from pfl.schemas import UserStory


def _fallback_story(theme: str) -> UserStory:
    return UserStory(
        theme=theme,
        title=f"Improve {theme}",
        story=(
            f"As a user, I want improvements in {theme} so that my experience is smoother and more reliable."
        ),
        acceptance_criteria=[
            f"Key {theme} flows work without errors",
            "User can complete the primary task in under 3 steps",
        ],
        edge_cases=["No network", "Empty state / no data", "Very large input"],
        non_goals=["Redesign unrelated screens", "Add new premium tiers"],
        suggested_metrics=["task_success_rate", "time_to_complete_task", "support_tickets_per_week"],
    )


async def _llm_story_with_retries(
    *, llm: LlmClient, pt: PrioritizedThemeRow, max_retries: int = 2, backoff_s: float = 0.75
) -> UserStory:
    schema_hint = (
        "{"
        "theme: string, title: string, story: string, acceptance_criteria: string[], "
        "edge_cases: string[], non_goals: string[], suggested_metrics: string[]"
        "}"
    )

    system = (
        "You are a senior product manager. "
        "Generate ONE user story for a theme. "
        "Return ONLY a single JSON object (no markdown, no code fences)."
    )

    user = (
        f"Theme: {pt.theme}\n"
        f"Priority score: {pt.priority_score} ({pt.priority_bucket})\n"
        f"Rationale: {pt.rationale}\n"
        f"Evidence (JSON): {pt.evidence}\n"
        "\n"
        "Write a crisp title, a user story statement (As a... I want... so that...), "
        "acceptance criteria, edge cases, non-goals, and suggested metrics."
    )

    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            data = await llm.chat_json(system=system, user=user, schema_hint=schema_hint)
            # Ensure theme presence
            if isinstance(data, dict) and not data.get("theme"):
                data["theme"] = pt.theme
            return UserStory(**data)
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt >= max_retries:
                break
            time.sleep(backoff_s * (2**attempt))

    raise ValueError(f"LLM story generation failed after retries: {last_err}")


@dataclass(frozen=True)
class UserStoryGenerator:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    async def generate_for_run(self, *, run_id: int, top_n: int = 5, use_llm: bool = True) -> int:
        """Generate user stories from prioritized themes and persist to user_stories.

        Uses LLM with retries + strict JSON parsing through [`LlmClient.chat_json()`](src/pfl/connectors/llm_client.py:1)
        and validates output using [`UserStory`](src/pfl/schemas.py:94). Falls back to deterministic templates.
        """
        t = StageTimer.start(prefix="agent3.stories", run_id=run_id)
        try:
            engine = self._engine()
            llm = LlmClient(self.settings) if use_llm else None

            import logging

            logger = logging.getLogger("pfl.agent3")
            logger.debug("agent3.stories.start", extra={"run_id": run_id, "top_n": top_n, "use_llm": use_llm})

            with Session(engine) as s, s.begin():
                # IMPORTANT: keep all ORM instance access within the active Session.
                # If we carry ORM instances outside the Session context, SQLAlchemy may
                # try to lazy-load/refresh attributes and raise DetachedInstanceError.
                themes = list(
                    s.execute(
                        select(PrioritizedThemeRow)
                        .where(PrioritizedThemeRow.run_id == run_id)
                        .order_by(PrioritizedThemeRow.priority_score.desc())
                        .limit(top_n)
                    ).scalars()
                )

                inserted = 0
                for pt in themes:
                    theme = str(pt.theme)

                    existing = s.execute(
                        select(UserStoryRow.id).where(
                            UserStoryRow.run_id == run_id,
                            UserStoryRow.theme == theme,
                        )
                    ).first()
                    if existing:
                        continue

                    story: UserStory
                    if llm and use_llm:
                        try:
                            story = await _llm_story_with_retries(llm=llm, pt=pt)
                        except Exception:
                            story = _fallback_story(theme)
                    else:
                        story = _fallback_story(theme)

                    row = UserStoryRow(
                        run_id=run_id,
                        theme=story.theme,
                        title=story.title,
                        story=story.story,
                        acceptance_criteria=story.acceptance_criteria,
                        edge_cases=story.edge_cases,
                        non_goals=story.non_goals,
                        suggested_metrics=story.suggested_metrics,
                    )
                    s.add(row)
                    inserted += 1

            logger.debug(
                "agent3.stories.done",
                extra={"run_id": run_id, "inserted": inserted, "themes": len(themes), "top_n": top_n},
            )
            t.done(inserted=inserted, themes=len(themes), top_n=top_n)
            return inserted
        except Exception as e:
            logger.exception("agent3.stories.failed", extra={"run_id": run_id})
            t.failed(error=e)
            raise
