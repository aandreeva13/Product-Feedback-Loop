from __future__ import annotations

from datetime import datetime
from hashlib import sha256

from dateutil import parser as date_parser

from pfl.connectors.base import CollectParams, Connector
from pfl.connectors.tavily_client import TavilyClient
from pfl.schemas import RawReview, Source


class TrustpilotConnector(Connector):
    source = Source.trustpilot

    def __init__(self, tavily: TavilyClient):
        self._tavily = tavily

    async def collect(self, params: CollectParams) -> list[RawReview]:
        # NOTE: Trustpilot blocks heavily; this relies on Tavily extraction.
        # We search for relevant review pages for the target domain/company.
        query = f"site:trustpilot.com {params.target} reviews"
        res = await self._tavily.search(query, max_results=min(10, max(3, params.limit // 5)))

        out: list[RawReview] = []
        for item in res.get("results", []):
            url = item.get("url")
            raw = item
            raw_content = (item.get("raw_content") or "").strip()
            if not raw_content:
                continue

            # Heuristic parsing: since Tavily returns unstructured text, we store it as body.
            # A stronger implementation would parse individual reviews.
            source_ref = sha256((url or raw_content[:200]).encode("utf-8")).hexdigest()[:24]

            out.append(
                RawReview(
                    source=Source.trustpilot,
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
                break

        return out


def _try_parse_dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return date_parser.parse(v)
    except Exception:
        return None
