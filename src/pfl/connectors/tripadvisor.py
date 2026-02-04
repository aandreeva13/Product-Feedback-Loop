from __future__ import annotations

from datetime import datetime
from hashlib import sha256

from dateutil import parser as date_parser

from pfl.connectors.base import CollectParams, Connector
from pfl.connectors.tavily_client import TavilyClient
from pfl.schemas import RawReview, Source


class TripadvisorConnector(Connector):
    source = Source.tripadvisor

    def __init__(self, tavily: TavilyClient):
        self._tavily = tavily

    async def collect(self, params: CollectParams) -> list[RawReview]:
        query = f"site:tripadvisor.com {params.target} reviews"

        max_pages = max(1, int(params.max_pages))
        per_page = 5

        out: list[RawReview] = []
        for page in range(max_pages):
            res = await self._tavily.search(
                f"{query} page {page + 1}",
                max_results=min(per_page, max(1, params.limit - len(out))),
            )

            for item in res.get("results", []):
                url = item.get("url")
                raw = item

                # Tavily's `raw_content` is best-effort and is frequently empty for TripAdvisor.
                # For the MVP we still want *some* review text so downstream analysis can run.
                # Fall back to snippet/content/title when raw_content is unavailable.
                raw_content = (item.get("raw_content") or "").strip()
                if not raw_content:
                    raw_content = (item.get("content") or "").strip()
                if not raw_content:
                    raw_content = (item.get("snippet") or "").strip()
                if not raw_content:
                    raw_content = (item.get("title") or "").strip()
                if not raw_content:
                    continue

                source_ref = sha256((url or raw_content[:200]).encode("utf-8")).hexdigest()[:24]

                out.append(
                    RawReview(
                        source=Source.tripadvisor,
                        source_ref=source_ref,
                        url=url,
                        author=None,
                        title=item.get("title"),
                        body=raw_content,
                        rating=None,
                        language=None,
                        created_at=_try_parse_dt(item.get("published_date")),
                        raw=raw,
                    )
                )
                if len(out) >= params.limit:
                    return out

            if len(out) >= params.limit:
                return out

        return out


def _try_parse_dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return date_parser.parse(v)
    except Exception:
        return None
