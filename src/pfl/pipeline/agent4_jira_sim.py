from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.db import JiraSimResultRow, UserStoryRow


@dataclass(frozen=True)
class JiraSimAgent:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    def simulate_for_run(self, *, run_id: int, limit: int | None = None) -> int:
        engine = self._engine()

        with Session(engine) as s, s.begin():
            q = select(UserStoryRow).where(UserStoryRow.run_id == run_id).order_by(UserStoryRow.id.asc())
            if limit:
                q = q.limit(limit)
            stories = list(s.execute(q).scalars())

            inserted = 0
            for idx, st in enumerate(stories, start=1):
                issue_key = f"SIM-{run_id}-{idx}"

                exists = s.execute(select(JiraSimResultRow.id).where(JiraSimResultRow.issue_key == issue_key)).first()
                if exists:
                    continue

                payload = {
                    "project": "SIM",
                    "issue_type": "Story",
                    "summary": st.title,
                    "description": st.story,
                    "acceptance_criteria": st.acceptance_criteria,
                    "suggested_metrics": st.suggested_metrics,
                    "theme": st.theme,
                    "run_id": run_id,
                }

                row = JiraSimResultRow(
                    run_id=run_id,
                    theme=st.theme,
                    issue_key=issue_key,
                    payload=payload,
                )
                s.add(row)
                inserted += 1

            return inserted
