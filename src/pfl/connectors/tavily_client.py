from __future__ import annotations

from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class TavilyClient:
    api_key: str

    async def search(self, query: str, *, max_results: int = 5) -> dict:
        """Call Tavily Search API.

        This is a thin wrapper; connectors decide query composition and parsing.
        """
        url = "https://api.tavily.com/search"
        payload = {
            "api_key": self.api_key,
            "query": query,
            "max_results": max_results,
            "include_answer": False,
            "include_raw_content": True,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            return r.json()
