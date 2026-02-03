from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.connectors.llm_client import LlmClient
from pfl.db import AnalyzedItemRow, RawReviewRow
from pfl.schemas import AnalyzedItem, Intent, Sentiment, Severity, Source


def _coerce_first_json_obj(text: str) -> dict[str, Any]:
    """Extract and parse the first JSON object from a string.

    This is stricter than "best effort": it only accepts a JSON object and
    raises on failure. Useful when LLM returns code fences or extra prose.
    """

    if not text:
        raise ValueError("Empty LLM response")

    # fast-path
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("LLM JSON must be an object")
        return data
    except json.JSONDecodeError:
        pass

    # strip common fences
    stripped = text.strip()
    stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"\s*```$", "", stripped)

    # find first {...} block (naive but effective for single-object responses)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Could not locate JSON object in response")

    candidate = stripped[start : end + 1]
    data = json.loads(candidate)
    if not isinstance(data, dict):
        raise ValueError("LLM JSON must be an object")
    return data


def _fallback_analyze(text: str, *, source: Source, source_ref: str) -> AnalyzedItem:
    cleaned = (text or "").strip()
    lower = cleaned.lower()

    intent = Intent.other
    if any(k in lower for k in ["bug", "crash", "error", "broken", "issue", "doesn't work", "doesnt work"]):
        intent = Intent.bug
    elif any(k in lower for k in ["feature", "would like", "please add", "request", "wish it had"]):
        intent = Intent.feature_request
    elif any(k in lower for k in ["how do i", "can i", "question", "?", "help"]):
        intent = Intent.question
    elif any(k in lower for k in ["love", "great", "amazing", "excellent", "perfect", "awesome"]):
        intent = Intent.praise

    sentiment = Sentiment.neutral
    if any(k in lower for k in ["love", "great", "amazing", "excellent", "perfect", "awesome"]):
        sentiment = Sentiment.positive
    if any(k in lower for k in ["hate", "awful", "terrible", "bad", "worst", "useless"]):
        sentiment = Sentiment.negative

    severity = Severity.low
    if any(k in lower for k in ["broken", "can't", "cannot", "cant", "doesn't work", "doesnt work", "stuck"]):
        severity = Severity.medium
    if any(k in lower for k in ["crash", "data loss", "payment", "security", "fraud"]):
        severity = Severity.high
    if any(k in lower for k in ["urgent", "critical", "outage", "unusable"]):
        severity = Severity.critical

    theme = "General"
    if any(k in lower for k in ["login", "sign in", "signin", "password", "2fa"]):
        theme = "Auth"
    elif any(k in lower for k in ["payment", "billing", "price", "refund", "charge"]):
        theme = "Billing"
    elif any(k in lower for k in ["slow", "performance", "lag", "freeze"]):
        theme = "Performance"
    elif any(k in lower for k in ["search", "filter", "sort"]):
        theme = "Search"

    key_points = []
    if cleaned:
        key_points = [cleaned[:140]]

    return AnalyzedItem(
        raw_review_source=source,
        raw_review_source_ref=source_ref,
        cleaned_text=cleaned,
        summary=(cleaned[:240] + ("..." if len(cleaned) > 240 else "")) or "(empty)",
        key_points=key_points,
        intent=intent,
        sentiment=sentiment,
        severity=severity,
        theme=theme,
    )


async def _llm_analyze_with_retries(
    *, llm: LlmClient, rr: RawReviewRow, max_retries: int = 2, backoff_s: float = 0.75
) -> AnalyzedItem:
    """LLM analyze with retries + strict parsing + Pydantic validation."""

    schema_hint = (
        "{"
        "cleaned_text: string, summary: string, key_points: string[], "
        "intent: 'Bug|FeatureRequest|Praise|Question|Other', "
        "sentiment: 'Positive|Neutral|Negative', "
        "severity: 'LOW|MEDIUM|HIGH|CRITICAL', "
        "theme: string"
        "}"
    )

    system = (
        "You are a product feedback analyst. "
        "Return ONLY a single JSON object (no markdown, no code fences). "
        "Be concise and factual."
    )

    user = (
        "Analyze the review and return JSON matching the schema.\n\n"
        f"SOURCE: {rr.source}\n"
        f"SOURCE_REF: {rr.source_ref}\n"
        f"REVIEW_TITLE: {rr.title or ''}\n"
        f"REVIEW_BODY: {rr.body}\n"
    )

    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            data = await llm.chat_json(system=system, user=user, schema_hint=schema_hint)

            # llm.chat_json already json.loads() but we still harden for providers
            # that might wrap or return non-dict.
            if not isinstance(data, dict):
                raise ValueError("LLM returned non-object JSON")

            # Pydantic validation (and enum coercion via schema)
            return AnalyzedItem(
                raw_review_source=Source(rr.source),
                raw_review_source_ref=rr.source_ref,
                cleaned_text=str(data.get("cleaned_text") or (rr.body or "").strip()),
                summary=str(data.get("summary") or ""),
                key_points=list(data.get("key_points") or []),
                intent=Intent(str(data.get("intent") or "Other")),
                sentiment=Sentiment(str(data.get("sentiment") or "Neutral")),
                severity=Severity(str(data.get("severity") or "LOW")),
                theme=str(data.get("theme") or "General"),
            )
        except Exception as e:  # noqa: BLE001 - boundary, we fallback after retries
            last_err = e
            if attempt >= max_retries:
                break
            time.sleep(backoff_s * (2**attempt))

    raise ValueError(f"LLM analysis failed after retries: {last_err}")


@dataclass(frozen=True)
class FeedbackAnalyst:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    async def analyze_run(self, *, run_id: int, use_llm: bool = True, limit: int | None = None) -> int:
        """Analyze raw reviews for a run and persist to analyzed_items.

        Produces Pydantic-validated JSON: cleaned_text, summary, key_points,
        intent, sentiment, severity, theme.

        Falls back to deterministic heuristics if `use_llm=False` or LLM fails.

        This is idempotent per (run_id, source_review_id).
        """

        engine = self._engine()
        llm = LlmClient(self.settings) if use_llm else None

        inserted = 0
        with Session(engine) as s, s.begin():
            q = select(RawReviewRow).where(RawReviewRow.run_id == run_id).order_by(RawReviewRow.id.desc())
            if limit:
                q = q.limit(limit)
            raw_rows = list(s.execute(q).scalars())

            for rr in raw_rows:
                exists = s.execute(
                    select(AnalyzedItemRow.id).where(
                        AnalyzedItemRow.run_id == run_id,
                        AnalyzedItemRow.source_review_id == rr.id,
                    )
                ).first()
                if exists:
                    continue

                analyzed: AnalyzedItem
                if llm and use_llm:
                    try:
                        analyzed = await _llm_analyze_with_retries(llm=llm, rr=rr)
                    except Exception:
                        analyzed = _fallback_analyze(rr.body, source=Source(rr.source), source_ref=rr.source_ref)
                else:
                    analyzed = _fallback_analyze(rr.body, source=Source(rr.source), source_ref=rr.source_ref)

                row = AnalyzedItemRow(
                    run_id=run_id,
                    source_review_id=rr.id,
                    raw_source=analyzed.raw_review_source.value,
                    raw_source_ref=analyzed.raw_review_source_ref,
                    cleaned_text=analyzed.cleaned_text,
                    summary=analyzed.summary,
                    key_points=analyzed.key_points,
                    intent=analyzed.intent.value,
                    sentiment=analyzed.sentiment.value,
                    severity=analyzed.severity.value,
                    theme=analyzed.theme,
                )
                s.add(row)
                inserted += 1

        return inserted
