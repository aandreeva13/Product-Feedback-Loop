from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.db import JiraSimResultRow, NotificationSimResultRow


@dataclass(frozen=True)
class SimPersistence:
    """Minimal persistence helpers for simulation outputs.

    These are intentionally small and synchronous (SQLAlchemy Session) to keep
    them easy to call from CLI/dev scripts and LangGraph nodes.
    """

    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    def write_jira_sim_result(
        self,
        *,
        run_id: int,
        theme: str,
        issue_key: str,
        payload: dict,
        created_at: datetime | None = None,
    ) -> int:
        engine = self._engine()
        row = JiraSimResultRow(
            run_id=run_id,
            theme=theme,
            issue_key=issue_key,
            payload=payload,
            created_at=created_at or datetime.utcnow(),
        )
        with Session(engine) as s, s.begin():
            s.add(row)
            s.flush()  # allocate PK
            return int(row.id)

    def write_notification_sim_result(
        self,
        *,
        run_id: int,
        status: str = "simulated",
        critical_alert_preview: str | None = None,
        run_summary_preview: str | None = None,
        payload: dict,
        created_at: datetime | None = None,
    ) -> int:
        engine = self._engine()
        row = NotificationSimResultRow(
            run_id=run_id,
            status=status,
            critical_alert_preview=critical_alert_preview,
            run_summary_preview=run_summary_preview,
            payload=payload,
            created_at=created_at or datetime.utcnow(),
        )
        with Session(engine) as s, s.begin():
            s.add(row)
            s.flush()
            return int(row.id)
