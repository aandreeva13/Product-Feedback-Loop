from __future__ import annotations

import asyncio
import random

from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class TavilyClient:
    api_key: str

    async def search(self, query: str, *, max_results: int = 5) -> dict:
        """Call Tavily Search API with retries/backoff on transient failures."""
        url = "https://api.tavily.com/search"
        payload = {
            "api_key": self.api_key,
            "query": query,
            "max_results": max_results,
            "include_answer": False,
            "include_raw_content": True,
        }

        # Retry only on network-ish errors or 429/5xx.
        max_retries = 3
        base_backoff_s = 0.5

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    r = await client.post(url, json=payload)
                    if r.status_code in (429, 500, 502, 503, 504):
                        r.raise_for_status()
                    r.raise_for_status()
                    return r.json()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as e:
                last_err = e
                if isinstance(e, httpx.HTTPStatusError):
                    code = e.response.status_code
                    if code not in (429, 500, 502, 503, 504):
                        raise

                if attempt >= max_retries:
                    break

                # exponential backoff with jitter
                sleep_s = (base_backoff_s * (2**attempt)) * (0.75 + random.random() * 0.5)
                await asyncio.sleep(sleep_s)

        raise last_err if last_err else RuntimeError("Tavily search failed")
