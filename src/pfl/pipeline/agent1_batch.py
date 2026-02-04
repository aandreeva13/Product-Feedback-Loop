from __future__ import annotations

import asyncio
import random
from typing import Any

from pfl.connectors.llm_client import LlmClient


def _is_transient_llm_error(e: Exception) -> bool:
    # Minimal heuristic: retry on network-ish errors surfaced by httpx,
    # and generic rate limit wording.
    msg = str(e).lower()
    return (
        "timeout" in msg
        or "timed out" in msg
        or "429" in msg
        or "rate limit" in msg
        or "temporarily" in msg
        or "connection" in msg
    )


async def llm_analyze_batch_json(
    *,
    llm: LlmClient,
    system: str,
    user: str,
    schema_hint: str,
    max_retries: int = 2,
) -> list[dict[str, Any]]:
    """Call the LLM expecting a JSON array of objects.

    We reuse `LlmClient.chat_json()` by wrapping the array into an object:
    { items: [...] }
    to match the existing parser.
    """

    wrapped_schema = "{ items: " + schema_hint + " }"
    last_err: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            data = await llm.chat_json(system=system, user=user, schema_hint=wrapped_schema)
            items = data.get("items") if isinstance(data, dict) else None
            if not isinstance(items, list):
                raise ValueError("LLM did not return items[]")
            out: list[dict[str, Any]] = []
            for it in items:
                if isinstance(it, dict):
                    out.append(it)
            return out
        except Exception as e:  # noqa: BLE001
            last_err = e
            if attempt >= max_retries or not _is_transient_llm_error(e):
                raise
            backoff = (0.6 * (2**attempt)) * (0.75 + random.random() * 0.5)
            await asyncio.sleep(backoff)

    raise last_err if last_err else RuntimeError("batch LLM failed")


async def run_limited(
    items: list[Any],
    *,
    limit: int,
    worker,
) -> list[Any]:
    sem = asyncio.Semaphore(max(1, int(limit)))

    async def _one(x: Any):
        async with sem:
            return await worker(x)

    return await asyncio.gather(*[_one(x) for x in items])
