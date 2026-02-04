from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import logging

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from pfl.config import Settings
from pfl.db import AnalyzedItemRow, PrioritizedThemeRow
from pfl.pipeline.timing import StageTimer
from pfl.schemas import PriorityBucket

logger = logging.getLogger("pfl.agent2")


def _bucket(score: float) -> PriorityBucket:
    if score >= 80:
        return PriorityBucket.p0
    if score >= 55:
        return PriorityBucket.p1
    if score >= 30:
        return PriorityBucket.p2
    return PriorityBucket.p3


@dataclass(frozen=True)
class Prioritizer:
    settings: Settings

    def _engine(self):
        return create_engine(self.settings.database_url)

    def _sessionmaker(self):
        # Safety net: avoid attribute expiration on commit. This does NOT replace
        # the core rule: don't use ORM instances outside an active Session.
        return sessionmaker(bind=self._engine(), expire_on_commit=False)

    def prioritize_run(self, *, run_id: int, top_n: int = 10) -> list[dict]:
        """Group analyzed items by theme and persist prioritized themes for a run.

        Key invariants:
        - Agent 2 does NOT consume ORM instances produced by other stages.
        - Load analyzed items as primitive columns (no ORM objects) inside an active Session.
        - Convert DB rows into plain dicts immediately and group by theme.
        - Write prioritized themes within the same Session.
        """
        t = StageTimer.start(prefix="agent2.prioritize", run_id=run_id)
        try:
            logger.debug("agent2.prioritize.start", extra={"run_id": run_id, "top_n": top_n})
            SessionLocal = self._sessionmaker()

            with SessionLocal() as s, s.begin():
                # Load run-scoped analyzed items as primitive columns to avoid DetachedInstanceError.
                rows = s.execute(
                    select(
                        AnalyzedItemRow.theme,
                        AnalyzedItemRow.severity,
                        AnalyzedItemRow.intent,
                        AnalyzedItemRow.sentiment,
                        AnalyzedItemRow.summary,
                        AnalyzedItemRow.raw_source,
                        AnalyzedItemRow.raw_source_ref,
                        AnalyzedItemRow.source_review_id,
                    ).where(AnalyzedItemRow.run_id == run_id)
                ).all()

                items = [
                    {
                        "theme": r.theme,
                        "severity": r.severity,
                        "intent": r.intent,
                        "sentiment": r.sentiment,
                        "summary": r.summary,
                        "raw_source": r.raw_source,
                        "raw_source_ref": r.raw_source_ref,
                        "source_review_id": int(r.source_review_id),
                    }
                    for r in rows
                ]

                logger.info("agent2.analyzed_loaded", extra={"run_id": run_id, "analyzed_count": len(items)})

                by_theme: dict[str, list[dict]] = defaultdict(list)
                for it in items:
                    by_theme[str(it.get("theme") or "(missing)")].append(it)

                results: list[PrioritizedThemeRow] = []
                for theme, theme_items in by_theme.items():
                    # simple heuristic score: volume + severity weighting
                    volume = len(theme_items)
                    sev_weight = 0.0
                    for r in theme_items:
                        sev = (str(r.get("severity") or "")).upper()
                        sev_weight += {"CRITICAL": 4.0, "HIGH": 2.5, "MEDIUM": 1.5, "LOW": 1.0}.get(sev, 1.0)

                    score = min(100.0, (volume * 10.0) + (sev_weight * 10.0))
                    bucket = _bucket(score)

                    evidence = {
                        "volume": volume,
                        "severity_points": sev_weight,
                        "sample_summaries": [r.get("summary") for r in theme_items[:3]],
                        "raw_refs": [
                            {
                                "raw_source": r.get("raw_source"),
                                "raw_source_ref": r.get("raw_source_ref"),
                                "source_review_id": r.get("source_review_id"),
                            }
                            for r in theme_items[:5]
                        ],
                    }
                    rationale = (
                        f"Theme '{theme}' appears in {volume} items; severity-weighted score={score:.1f} "
                        f"(bucket {bucket.value})."
                    )

                    # upsert-ish: if exists for run/theme, update; else insert
                    existing = s.execute(
                        select(PrioritizedThemeRow).where(
                            PrioritizedThemeRow.run_id == run_id,
                            PrioritizedThemeRow.theme == theme,
                        )
                    ).scalar_one_or_none()
                    if existing:
                        existing.priority_score = score
                        existing.priority_bucket = bucket.value
                        existing.rationale = rationale
                        existing.evidence = evidence
                        results.append(existing)
                    else:
                        row = PrioritizedThemeRow(
                            run_id=run_id,
                            theme=theme,
                            priority_score=score,
                            priority_bucket=bucket.value,
                            rationale=rationale,
                            evidence=evidence,
                        )
                        s.add(row)
                        results.append(row)

                s.flush()

                # return sorted by score desc
                results.sort(key=lambda r: float(r.priority_score), reverse=True)
                top = results[:top_n]

                out = [
                    {
                        "id": int(r.id),
                        "run_id": int(r.run_id),
                        "theme": r.theme,
                        "priority_score": float(r.priority_score),
                        "priority_bucket": r.priority_bucket,
                    }
                    for r in top
                ]

            logger.debug(
                "agent2.prioritize.done",
                extra={"run_id": run_id, "themes": len(out), "analyzed_items": len(items), "top_n": top_n},
            )
            t.done(themes=len(out), analyzed_items=len(items), top_n=top_n)
            return out
        except Exception as e:
            logger.exception("agent2.prioritize.failed", extra={"run_id": run_id})
            t.failed(error=e)
            raise
