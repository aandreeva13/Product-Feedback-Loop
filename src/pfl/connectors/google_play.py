from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

from dateutil import parser as date_parser

from pfl.connectors.base import CollectParams, Connector
from pfl.connectors.tavily_client import TavilyClient
from pfl.schemas import RawReview, Source


@dataclass(frozen=True)
class GooglePlayConnector(Connector):
    """Tavily-based Google Play reviews collector.

    Constraints (per request):
    - Web scraped via Tavily (no official store APIs).
    - Accepts either a Play Store URL or an app id (package name).
    - Stores Tavily `raw_payload` for debugging in `RawReview.raw`.

    Note: Tavily returns unstructured extracted text; we therefore:
    - discover the canonical app page URL when needed
    - fetch raw_content for that page
    - split into review-like chunks heuristically

    This keeps the pipeline moving; parsing can be upgraded later with a dedicated extractor.
    """

    source = Source.google_play

    tavily: TavilyClient

    async def collect(self, params: CollectParams) -> list[RawReview]:
        app_url, app_id = await self._resolve_target(params.target)

        # 1) Try to find a "reviews"-like page / discussions around reviews
        # Google Play's reviews are often behind dynamic loading; Tavily raw_content can still contain snippets.
        query = f"site:play.google.com {app_id or ''} {app_url or ''} reviews rating"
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

        # URL provided
        if t.startswith("http://") or t.startswith("https://"):
            app_id = _parse_google_play_app_id_from_url(t)
            return t, app_id

        # app id (package name)
        if re.match(r"^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)+$", t):
            app_id = t
            app_url = f"https://play.google.com/store/apps/details?id={app_id}"
            return app_url, app_id

        # fallback: discover
        query = f"site:play.google.com {t} app details id"
        res = await self.tavily.search(query, max_results=5)
        for item in res.get("results", []):
            url = item.get("url")
            if not url:
                continue
            app_id = _parse_google_play_app_id_from_url(url)
            if app_id:
                return url, app_id

        return None, None


def _parse_google_play_app_id_from_url(url: str) -> str | None:
    m = re.search(r"[?&]id=([^&]+)", url)
    if not m:
        return None
    return m.group(1).strip() or None


def _stable_source_ref(source: str, url: str | None, body: str) -> str:
    # Dedup requirement: (source, source_ref) should be stable.
    return sha256(((url or "") + "\n" + body).encode("utf-8")).hexdigest()[:24]


def _split_reviewish_chunks(raw_content: str) -> list[str]:
    """Heuristic splitter.

    Tavily raw_content is long; split by blank lines and keep moderately sized chunks.
    """

    chunks = [c.strip() for c in re.split(r"\n\s*\n+", raw_content) if c.strip()]
    out: list[str] = []
    for c in chunks:
        # Keep chunks that look like feedback and not pure navigation chrome.
        if len(c) < 40:
            continue
        if len(c) > 1200:
            # further split huge chunks
            parts = [p.strip() for p in re.split(r"(?<=[.!?])\s{2,}", c) if p.strip()]
            out.extend(parts[:5])
        else:
            out.append(c)
    return out


def _try_extract_rating(text: str) -> float | None:
    # extremely loose heuristics, e.g. "Rated 4 stars" or "4/5"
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
