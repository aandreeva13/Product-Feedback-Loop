from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from dateutil import parser as date_parser

from pfl.connectors.base import CollectParams, Connector
from pfl.connectors.tavily_client import TavilyClient
from pfl.schemas import RawReview, Source


@dataclass(frozen=True)
class AppleAppStoreConnector(Connector):
    """Tavily-based Apple App Store reviews collector.

    Constraints (per request):
    - Web scraped via Tavily (no official store APIs).
    - Accepts either an App Store URL or an identifier like `id123456789`.
    - Stores Tavily `raw_payload` for debugging in `RawReview.raw`.

    App Store review pages are dynamic and localized; we do discovery + heuristic extraction.
    """

    source = Source.apple_app_store

    tavily: TavilyClient

    async def collect(self, params: CollectParams) -> list[RawReview]:
        app_url, app_id = await self._resolve_target(params.target)

        query = f"site:apps.apple.com {app_id or ''} {app_url or ''} reviews rating"
        res = await self.tavily.search(query, max_results=min(10, max(3, params.limit // 5)))

        out: list[RawReview] = []
        for item in res.get("results", []):
            url = item.get("url") or app_url
            raw = {
                "tavily": item,
                "resolved": {"app_url": app_url, "app_id": app_id, "query": query},
            }
            raw_content = (item.get("raw_content") or "").strip()
            if not raw_content:
                continue

            for body in _split_reviewish_chunks(raw_content):
                if not body:
                    continue

                source_ref = _stable_source_ref(self.source.value, url, body)
                out.append(
                    RawReview(
                        source=self.source,
                        source_ref=source_ref,
                        url=url,
                        author=None,
                        title=item.get("title"),
                        body=body,
                        rating=_try_extract_rating(body),
                        language=None,
                        created_at=_try_parse_dt(item.get("published_date")),
                        raw=raw,
                    )
                )
                if len(out) >= params.limit:
                    return out

        return out

    async def _resolve_target(self, target: str) -> tuple[str | None, str | None]:
        t = target.strip()

        if t.startswith("http://") or t.startswith("https://"):
            app_id = _parse_app_store_id(t)
            return t, app_id

        # Accept "id123456789" or just digits.
        m = re.match(r"^(?:id)?(\d{6,})$", t)
        if m:
            app_id = f"id{m.group(1)}"
            # Country unknown; use US as default for discovery.
            app_url = f"https://apps.apple.com/us/app/{app_id}"
            return app_url, app_id

        query = f"site:apps.apple.com {t} app id"
        res = await self.tavily.search(query, max_results=5)
        for item in res.get("results", []):
            url = item.get("url")
            if not url:
                continue
            app_id = _parse_app_store_id(url)
            if app_id:
                return url, app_id

        return None, None


def _parse_app_store_id(url: str) -> str | None:
    m = re.search(r"\bid\d{6,}\b", url)
    if not m:
        return None
    return m.group(0)


def _stable_source_ref(source: str, url: str | None, body: str) -> str:
    return sha256(((url or "") + "\n" + body).encode("utf-8")).hexdigest()[:24]


def _split_reviewish_chunks(raw_content: str) -> list[str]:
    chunks = [c.strip() for c in re.split(r"\n\s*\n+", raw_content) if c.strip()]
    out: list[str] = []
    for c in chunks:
        if len(c) < 40:
            continue
        if len(c) > 1200:
            parts = [p.strip() for p in re.split(r"(?<=[.!?])\s{2,}", c) if p.strip()]
            out.extend(parts[:5])
        else:
            out.append(c)
    return out


def _try_extract_rating(text: str) -> float | None:
    m = re.search(r"\b([1-5])\s*/\s*5\b", text)
    if m:
        return float(m.group(1))

    m = re.search(r"\b([1-5])\s*stars?\b", text, flags=re.IGNORECASE)
    if m:
        return float(m.group(1))

    return None


def _try_parse_dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return date_parser.parse(v)
    except Exception:
        return None
