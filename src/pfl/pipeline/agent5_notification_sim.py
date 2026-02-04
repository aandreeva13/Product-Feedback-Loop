from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.db import (
    AnalyzedItemRow,
    JiraSimResultRow,
    NotificationSimResultRow,
    PrioritizedThemeRow,
)
from pfl.pipeline.timing import StageTimer

logger = logging.getLogger("pfl.agent5")


@dataclass(frozen=True)
class NotificationSimAgent:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    def simulate_for_run(self, *, run_id: int) -> int:
        """Simulate notifications (no Slack/Teams/email).

        - Loads CRITICAL analyzed items and P0 themes for the run.
        - Produces preview strings + payload JSON with message blocks and related SIM issue keys.
        - Persists to notification_sim_results.
        """
        t = StageTimer.start(prefix="agent5.notify_sim", run_id=run_id)
        try:
            logger.debug("agent5.notify_sim.start", extra={"run_id": run_id})
            engine = self._engine()

            # Keep all ORM usage within the active Session/transaction.
            with Session(engine) as s, s.begin():
                # Fetch ORM rows.
                critical_items = list(
                    s.execute(
                        select(AnalyzedItemRow)
                        .where(AnalyzedItemRow.run_id == run_id)
                        .where(AnalyzedItemRow.severity == "CRITICAL")
                        .order_by(AnalyzedItemRow.id.asc())
                    ).scalars()
                )

                p0_themes = list(
                    s.execute(
                        select(PrioritizedThemeRow)
                        .where(PrioritizedThemeRow.run_id == run_id)
                        .where(PrioritizedThemeRow.priority_bucket == "P0")
                        .order_by(PrioritizedThemeRow.priority_score.desc())
                    ).scalars()
                )

                # For context in the payload: related simulated issue keys
                issue_keys = list(
                    s.execute(
                        select(JiraSimResultRow.issue_key)
                        .where(JiraSimResultRow.run_id == run_id)
                        .order_by(JiraSimResultRow.id.asc())
                    ).scalars()
                )

                # Build everything that touches ORM attributes while still in-session.
                critical_alert_preview: str | None = None
                if critical_items:
                    lines = [f"CRITICAL alerts for run {run_id} (count={len(critical_items)})"]
                    for it in critical_items[:5]:
                        lines.append(f"- [{it.theme}] {it.summary[:120]}")
                    if len(critical_items) > 5:
                        lines.append(f"- ...and {len(critical_items) - 5} more")
                    critical_alert_preview = "\n".join(lines)

                run_summary_lines = [f"Run {run_id} summary"]
                if p0_themes:
                    run_summary_lines.append("P0 themes:")
                    for t in p0_themes[:5]:
                        run_summary_lines.append(f"- {t.theme}: score {t.priority_score:.1f} (P0)")
                else:
                    run_summary_lines.append("No P0 themes found.")
                if issue_keys:
                    run_summary_lines.append(f"Simulated issues: {', '.join(issue_keys[:10])}")
                run_summary_preview = "\n".join(run_summary_lines)

                blocks: list[dict] = []
                blocks.append({"type": "header", "text": f"Feedback Loop Run {run_id}"})

                if critical_items:
                    blocks.append({"type": "section", "text": "CRITICAL alerts"})
                    blocks.append(
                        {
                            "type": "bullets",
                            "items": [
                                {"theme": it.theme, "summary": it.summary[:200], "raw_source_ref": it.raw_source_ref}
                                for it in critical_items[:5]
                            ],
                        }
                    )

                blocks.append({"type": "section", "text": "Top P0 themes"})
                blocks.append(
                    {
                        "type": "table",
                        "rows": [
                            {
                                "theme": t.theme,
                                "priority_score": float(t.priority_score),
                                "priority_bucket": t.priority_bucket,
                            }
                            for t in p0_themes[:5]
                        ],
                    }
                )

                if issue_keys:
                    blocks.append({"type": "section", "text": "Related simulated Jira issues"})
                    blocks.append({"type": "list", "items": issue_keys})

                payload = {
                    "run_id": run_id,
                    "critical_count": len(critical_items),
                    "p0_theme_count": len(p0_themes),
                    "related_issue_keys": issue_keys,
                    "blocks": blocks,
                }

                row = NotificationSimResultRow(
                    run_id=run_id,
                    status="simulated",
                    critical_alert_preview=critical_alert_preview,
                    run_summary_preview=run_summary_preview,
                    payload=payload,
                )
                s.add(row)
                s.flush()
            logger.debug(
                "agent5.notify_sim.done",
                extra={
                    "run_id": run_id,
                    "inserted": 1,
                    "critical_items": len(critical_items),
                    "p0_themes": len(p0_themes),
                    "jira": len(issue_keys),
                },
            )
            t.done(inserted=1, critical_items=len(critical_items), p0_themes=len(p0_themes), jira=len(issue_keys))
            return 1
        except Exception as e:
            logger.exception("agent5.notify_sim.failed", extra={"run_id": run_id})
            t.failed(error=e)
            raise
