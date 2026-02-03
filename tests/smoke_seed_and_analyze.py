from __future__ import annotations

import asyncio
import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from pfl.config import settings
from pfl.pipeline.agent1_feedback_analyst import FeedbackAnalyst


def seed_raw_reviews(*, run_id: int) -> None:
    engine = create_engine(settings.database_url)
    with Session(engine) as s, s.begin():
        s.execute(
            text(
                """
                insert into raw_reviews(run_id, source, source_ref, body, collected_at, raw)
                values (:run_id, :source, :source_ref, :body, now(), '{}'::json)
                on conflict do nothing
                """
            ),
            {"run_id": run_id, "source": "trustpilot", "source_ref": "ref-1", "body": "App crashes on login"},
        )
        s.execute(
            text(
                """
                insert into raw_reviews(run_id, source, source_ref, body, collected_at, raw)
                values (:run_id, :source, :source_ref, :body, now(), '{}'::json)
                on conflict do nothing
                """
            ),
            {
                "run_id": run_id,
                "source": "trustpilot",
                "source_ref": "ref-2",
                "body": "Love the new UI, but billing page is slow",
            },
        )


async def main() -> None:
    run_id = 123
    seed_raw_reviews(run_id=run_id)
    analyst = FeedbackAnalyst(settings=settings)
    inserted = await analyst.analyze_run(run_id=run_id, use_llm=False, limit=50)
    print({"inserted_analyzed_items": inserted})


if __name__ == "__main__":
    if not os.environ.get("PFL_DATABASE_URL"):
        raise SystemExit("PFL_DATABASE_URL must be set")
    asyncio.run(main())
