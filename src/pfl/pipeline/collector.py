from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from pfl.config import Settings
from pfl.connectors.base import CollectParams, Connector
from pfl.db import RawReviewRow, Run
from pfl.schemas import RawReview


@dataclass(frozen=True)
class Collector:
    settings: Settings
    connector: Connector

    def _engine(self):
        return create_engine(self.settings.database_url)

    def _stable_dedupe_key(self, rr: RawReview) -> str:
        # Primary: (source, source_ref). Fallback: hash of (url + body).
        if rr.source_ref:
            return rr.source_ref
        return sha256(((rr.url or "") + rr.body).encode("utf-8")).hexdigest()[:24]

    async def collect(
        self,
        *,
        run_id: int,
        source: str,
        target: str,
        limit: int,
        since=None,
    ) -> dict:
        """Agent 0: collect reviews for a given run.

        The actual web discovery/extraction is delegated to the configured connector (Tavily-backed).
        Persists into raw_reviews with run_id scoping and returns inserted/ignored counts.
        """
        # Connector decides query parsing; we pass through the since param if provided.
        # `source` is accepted for API symmetry, but the configured connector defines the actual source.
        if source != self.connector.source.value:
            raise ValueError(f"Collector configured for {self.connector.source.value}, got source={source}")

        params = CollectParams(source=self.connector.source, target=target, limit=limit, since=since)
        raw_reviews = await self.connector.collect(params)

        # Normalize + dedupe in-memory
        seen: set[str] = set()
        deduped: list[RawReview] = []
        for rr in raw_reviews:
            key = self._stable_dedupe_key(rr)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(rr)

        # Persist
        engine = self._engine()
        inserted = 0
        ignored = 0
        with Session(engine) as s, s.begin():
            for rr in deduped:
                stmt = (
                    insert(RawReviewRow)
                    .values(
                        run_id=run_id,
                        source=rr.source.value,
                        source_ref=rr.source_ref,
                        url=rr.url,
                        author=rr.author,
                        title=rr.title,
                        body=rr.body,
                        rating=rr.rating,
                        language=rr.language,
                        created_at=rr.created_at,
                        collected_at=rr.collected_at,
                        raw=rr.raw,
                    )
                    .on_conflict_do_nothing(index_elements=["run_id", "source", "source_ref"])
                    .returning(RawReviewRow.id)
                )
                res = s.execute(stmt).first()
                if res:
                    inserted += 1
                else:
                    ignored += 1

        return {
            "run_id": run_id,
            "source": source,
            "target": target,
            "requested": limit,
            "collected": len(raw_reviews),
            "deduped": len(deduped),
            "inserted": inserted,
            "ignored": ignored,
        }
