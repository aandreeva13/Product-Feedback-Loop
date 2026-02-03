from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=datetime.utcnow)

    source: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(512))
    limit: Mapped[int] = mapped_column(Integer)

    stats: Mapped[dict] = mapped_column(JSON, default=dict)


class RawReviewRow(Base):
    __tablename__ = "raw_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Link to pipeline run for run-scoped querying.
    run_id: Mapped[int] = mapped_column(Integer, index=True)

    source: Mapped[str] = mapped_column(String(50), index=True)
    source_ref: Mapped[str] = mapped_column(String(256))
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    author: Mapped[str | None] = mapped_column(String(256), nullable=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    body: Mapped[str] = mapped_column(Text)

    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=datetime.utcnow)

    raw: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        UniqueConstraint("run_id", "source", "source_ref", name="uq_raw_reviews_run_source_ref"),
    )


class AnalyzedItemRow(Base):
    __tablename__ = "analyzed_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Link to pipeline run + source raw review row (required for run scoping)
    run_id: Mapped[int] = mapped_column(Integer, index=True)
    source_review_id: Mapped[int] = mapped_column(Integer, index=True)

    raw_source: Mapped[str] = mapped_column(String(50), index=True)
    raw_source_ref: Mapped[str] = mapped_column(String(256), index=True)

    cleaned_text: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    key_points: Mapped[list] = mapped_column(JSON)

    intent: Mapped[str] = mapped_column(String(32))
    sentiment: Mapped[str] = mapped_column(String(16))
    severity: Mapped[str] = mapped_column(String(16))

    theme: Mapped[str] = mapped_column(String(128), index=True)


class PrioritizedThemeRow(Base):
    __tablename__ = "prioritized_themes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    run_id: Mapped[int] = mapped_column(Integer, index=True)

    theme: Mapped[str] = mapped_column(String(128), index=True)
    priority_score: Mapped[float] = mapped_column(Float)
    priority_bucket: Mapped[str] = mapped_column(String(2))
    rationale: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)


class UserStoryRow(Base):
    __tablename__ = "user_stories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    run_id: Mapped[int] = mapped_column(Integer, index=True)

    theme: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(256))
    story: Mapped[str] = mapped_column(Text)

    acceptance_criteria: Mapped[list] = mapped_column(JSON)
    edge_cases: Mapped[list] = mapped_column(JSON, default=list)
    non_goals: Mapped[list] = mapped_column(JSON, default=list)
    suggested_metrics: Mapped[list] = mapped_column(JSON, default=list)


class JiraSimResultRow(Base):
    __tablename__ = "jira_sim_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=datetime.utcnow)

    # Optional link to a run (helps query by pipeline execution)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    theme: Mapped[str] = mapped_column(String(128), index=True)
    issue_key: Mapped[str] = mapped_column(String(64), unique=True)

    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class NotificationSimResultRow(Base):
    __tablename__ = "notification_sim_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=False), default=datetime.utcnow)

    # Optional link to a run (helps query by pipeline execution)
    run_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    status: Mapped[str] = mapped_column(String(32), default="simulated")
    critical_alert_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    run_summary_preview: Mapped[str | None] = mapped_column(Text, nullable=True)

    payload: Mapped[dict] = mapped_column(JSON, default=dict)
