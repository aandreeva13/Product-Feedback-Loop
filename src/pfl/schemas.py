from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Source(str, Enum):
    trustpilot = "trustpilot"
    tripadvisor = "tripadvisor"
    google_play = "google_play"
    apple_app_store = "apple_app_store"


class Intent(str, Enum):
    bug = "Bug"
    feature_request = "FeatureRequest"
    praise = "Praise"
    question = "Question"
    other = "Other"


class Sentiment(str, Enum):
    positive = "Positive"
    neutral = "Neutral"
    negative = "Negative"


class Severity(str, Enum):
    low = "LOW"
    medium = "MEDIUM"
    high = "HIGH"
    critical = "CRITICAL"


class RawReview(BaseModel):
    source: Source
    source_ref: str = Field(..., description="Unique reference in the source, if available")
    url: str | None = None

    author: str | None = None
    title: str | None = None
    body: str

    rating: float | None = Field(default=None, description="Normalized to 1..5 when possible")
    language: str | None = None

    created_at: datetime | None = None
    collected_at: datetime = Field(default_factory=lambda: datetime.utcnow())

    raw: dict[str, Any] = Field(default_factory=dict, description="Original source payload")


class AnalyzedItem(BaseModel):
    raw_review_source: Source
    raw_review_source_ref: str

    cleaned_text: str
    summary: str
    key_points: list[str]

    intent: Intent
    sentiment: Sentiment
    severity: Severity

    theme: str = Field(..., description="Short theme label used for grouping/clustering")


class ThemeGroup(BaseModel):
    theme: str
    items: list[AnalyzedItem]


class PriorityBucket(str, Enum):
    p0 = "P0"
    p1 = "P1"
    p2 = "P2"
    p3 = "P3"


class PrioritizedItem(BaseModel):
    theme: str
    priority_score: float
    priority_bucket: PriorityBucket

    rationale: str
    evidence: dict[str, Any] = Field(default_factory=dict)

    items: list[AnalyzedItem]


class UserStory(BaseModel):
    theme: str
    title: str
    story: str
    acceptance_criteria: list[str]
    edge_cases: list[str] = Field(default_factory=list)
    non_goals: list[str] = Field(default_factory=list)
    suggested_metrics: list[str] = Field(default_factory=list)


class JiraSimResult(BaseModel):
    issue_key: str
    status: str = "simulated"
    payload: dict[str, Any]


class NotificationSimResult(BaseModel):
    status: str = "simulated"
    critical_alert_preview: str | None = None
    run_summary_preview: str | None = None
