from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import asyncio

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.connectors.llm_client import LlmClient
from pfl.db import AnalyzedItemRow, RawReviewRow
from pfl.pipeline.timing import StageTimer
from pfl.schemas import AnalyzedItem, Intent, Sentiment, Severity, Source

logger = logging.getLogger("pfl.agent1")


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
    *,
    llm: LlmClient,
    rr: dict[str, Any],
    run_id: int,
    raw_review_id: int,
    max_retries: int = 2,
    backoff_s: float = 0.75,
    timeout_s: float = 60.0,
) -> AnalyzedItem:
    """LLM analyze with retries + strict parsing + Pydantic validation.

    Adds a hard per-request timeout so a single stuck provider call can't hang the run.
    """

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
        f"SOURCE: {rr['source']}\n"
        f"SOURCE_REF: {rr['source_ref']}\n"
        f"REVIEW_TITLE: {rr.get('title') or ''}\n"
        f"REVIEW_BODY: {rr['body']}\n"
    )

    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            logger.info(
                "agent1.llm_call_start",
                extra={"run_id": run_id, "raw_review_id": raw_review_id, "attempt": attempt, "timeout_s": timeout_s},
            )
            data = await asyncio.wait_for(
                llm.chat_json(system=system, user=user, schema_hint=schema_hint),
                timeout=timeout_s,
            )
            logger.info(
                "agent1.llm_call_end",
                extra={"run_id": run_id, "raw_review_id": raw_review_id, "attempt": attempt},
            )

            if not isinstance(data, dict):
                raise ValueError("LLM returned non-object JSON")

            return AnalyzedItem(
                raw_review_source=Source(rr["source"]),
                raw_review_source_ref=rr["source_ref"],
                cleaned_text=str(data.get("cleaned_text") or (rr.get("body") or "").strip()),
                summary=str(data.get("summary") or ""),
                key_points=list(data.get("key_points") or []),
                intent=Intent(str(data.get("intent") or "Other")),
                sentiment=Sentiment(str(data.get("sentiment") or "Neutral")),
                severity=Severity(str(data.get("severity") or "LOW")),
                theme=str(data.get("theme") or "General"),
            )
        except TimeoutError as e:
            last_err = e
            logger.warning(
                "agent1.llm_call_timeout",
                extra={"run_id": run_id, "raw_review_id": raw_review_id, "attempt": attempt, "timeout_s": timeout_s},
            )
        except Exception as e:  # noqa: BLE001 - boundary
            last_err = e
            logger.warning(
                "agent1.llm_call_error",
                extra={"run_id": run_id, "raw_review_id": raw_review_id, "attempt": attempt, "error": f"{type(e).__name__}: {e}"},
            )

        if attempt < max_retries:
            time.sleep(backoff_s * (2**attempt))

    raise ValueError(f"LLM analysis failed after retries: {last_err}")


@dataclass(frozen=True)
class FeedbackAnalyst:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    async def analyze_run(
        self,
        *,
        run_id: int,
        use_llm: bool = True,
        limit: int | None = None,
        preview_limit: int = 10,
        batch_size: int = 5,
        concurrency: int = 3,
        llm_timeout_s: float = 60.0,
        llm_max_retries: int = 2,
    ) -> int:
        """Analyze raw reviews for a run and persist to analyzed_items.

        Produces Pydantic-validated JSON: cleaned_text, summary, key_points,
        intent, sentiment, severity, theme.

        Falls back to deterministic heuristics if `use_llm=False` or LLM fails.

        This is idempotent per (run_id, source_review_id).
        """

        engine = self._engine()
        llm = LlmClient(self.settings) if use_llm else None

        inserted = 0
        t = StageTimer.start(prefix="agent1.analyze", run_id=run_id)
        try:
            # raw_count must be run-scoped (this is the number /status should use for step2).
            with Session(engine) as s:
                raw_count = int(
                    s.execute(select(func.count()).select_from(RawReviewRow).where(RawReviewRow.run_id == run_id)).scalar_one()
                )

            # If limit is not explicitly provided and raw_count is larger than preview_limit,
            # run a "preview" first.
            #
            # IMPORTANT: In the API/UI pipeline we expect step 2 to analyze ALL fetched items.
            # The previous behavior (auto-capping to preview_limit=10) made the UI appear
            # "stuck" at 10/N even though the pipeline continued and finished.
            effective_limit = limit
            if effective_limit is None:
                effective_limit = raw_count
                logger.info(
                    "agent1.full_run",
                    extra={"run_id": run_id, "raw_count": raw_count, "effective_limit": effective_limit},
                )

            logger.info(
                "agent1.start",
                extra={
                    "run_id": run_id,
                    "raw_count": raw_count,
                    "effective_limit": effective_limit,
                    "use_llm": bool(use_llm and llm is not None),
                    "llm_timeout_s": llm_timeout_s,
                    "llm_max_retries": llm_max_retries,
                },
            )

            # Read inputs (run-scoped) in one transaction.
            with Session(engine) as s, s.begin():
                q = (
                    select(
                        RawReviewRow.id,
                        RawReviewRow.source,
                        RawReviewRow.source_ref,
                        RawReviewRow.title,
                        RawReviewRow.body,
                    )
                    .where(RawReviewRow.run_id == run_id)
                    .order_by(RawReviewRow.id.asc())
                )
                if effective_limit:
                    q = q.limit(effective_limit)

                raw_rows = [
                    {"id": r.id, "source": r.source, "source_ref": r.source_ref, "title": r.title, "body": r.body}
                    for r in s.execute(q).all()
                ]

            logger.info("agent1.input_loaded", extra={"run_id": run_id, "raw_rows": len(raw_rows), "raw_count": raw_count})

            # Persist outputs in a separate transaction (don't keep a tx open while awaiting LLM).
            for rr in raw_rows:
                raw_id = int(rr["id"])

                # Report progress by counting existing analyzed rows (cheap count) + inserted this session.
                with Session(engine) as s:
                    analyzed_count = int(
                        s.execute(select(func.count()).select_from(AnalyzedItemRow).where(AnalyzedItemRow.run_id == run_id)).scalar_one()
                    )

                logger.info(
                    "agent1.review_start",
                    extra={"run_id": run_id, "raw_review_id": raw_id, "progress": f"{min(analyzed_count, raw_count)}/{raw_count}"},
                )

                with Session(engine) as s, s.begin():
                    exists = s.execute(
                        select(AnalyzedItemRow.id).where(
                            AnalyzedItemRow.run_id == run_id,
                            AnalyzedItemRow.source_review_id == raw_id,
                        )
                    ).first()
                    if exists:
                        logger.info("agent1.review_skip_exists", extra={"run_id": run_id, "raw_review_id": raw_id})
                        continue

                analyzed: AnalyzedItem
                if llm and use_llm:
                    analyzed = await _llm_analyze_with_retries(
                        llm=llm,
                        rr=rr,
                        run_id=run_id,
                        raw_review_id=raw_id,
                        max_retries=llm_max_retries,
                        timeout_s=llm_timeout_s,
                    )
                else:
                    analyzed = _fallback_analyze(rr.get("body") or "", source=Source(rr["source"]), source_ref=rr["source_ref"])

                logger.info("agent1.db_insert_start", extra={"run_id": run_id, "raw_review_id": raw_id})
                with Session(engine) as s, s.begin():
                    row = AnalyzedItemRow(
                        run_id=run_id,
                        source_review_id=raw_id,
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
                logger.info("agent1.db_insert_end", extra={"run_id": run_id, "raw_review_id": raw_id})
                inserted += 1

            t.done(inserted=inserted, raw=len(raw_rows), raw_count=raw_count)
            return inserted
        except Exception as e:
            t.failed(error=e)
            logger.exception("agent1.failed", extra={"run_id": run_id})
            raise
