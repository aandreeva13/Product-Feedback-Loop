from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.db import AnalyzedItemRow, PrioritizedThemeRow
from pfl.schemas import PriorityBucket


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

    def prioritize_run(self, *, run_id: int, top_n: int = 10) -> list[dict]:
        """Group analyzed items by theme and persist prioritized themes for a run.

        Returns plain dicts to avoid returning detached ORM instances.
        """

        engine = self._engine()

        with Session(engine) as s, s.begin():
            items = list(
                s.execute(select(AnalyzedItemRow).where(AnalyzedItemRow.run_id == run_id)).scalars()
            )

            by_theme: dict[str, list[AnalyzedItemRow]] = defaultdict(list)
            for it in items:
                by_theme[it.theme].append(it)

            results: list[PrioritizedThemeRow] = []
            for theme, rows in by_theme.items():
                # simple heuristic score: volume + severity weighting
                volume = len(rows)
                sev_weight = 0.0
                for r in rows:
                    sev = (r.severity or "").upper()
                    sev_weight += {"CRITICAL": 4.0, "HIGH": 2.5, "MEDIUM": 1.5, "LOW": 1.0}.get(sev, 1.0)

                score = min(100.0, (volume * 10.0) + (sev_weight * 10.0))
                bucket = _bucket(score)

                evidence = {
                    "volume": volume,
                    "severity_points": sev_weight,
                    "sample_summaries": [r.summary for r in rows[:3]],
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
            results.sort(key=lambda r: r.priority_score, reverse=True)
            top = results[:top_n]
            return [
                {
                    "id": int(r.id),
                    "run_id": int(r.run_id),
                    "theme": r.theme,
                    "priority_score": float(r.priority_score),
                    "priority_bucket": r.priority_bucket,
                }
                for r in top
            ]
