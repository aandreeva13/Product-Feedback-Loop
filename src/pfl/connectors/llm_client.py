from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from pfl.config import Settings


def _coerce_first_json_obj(text: str) -> dict[str, Any]:
    """Parse the first JSON object found in the model output.

    Handles common wrappers like markdown code fences.
    """

    if not text:
        raise ValueError("Empty LLM response")

    # try direct parse first
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("LLM JSON must be an object")
        return data
    except json.JSONDecodeError:
        pass

    stripped = text.strip()
    stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"\s*```$", "", stripped)

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"LLM did not return a JSON object. Content was: {text[:500]}")

    candidate = stripped[start : end + 1]
    data = json.loads(candidate)
    if not isinstance(data, dict):
        raise ValueError("LLM JSON must be an object")
    return data


@dataclass(frozen=True)
class LlmClient:
    """Minimal JSON-returning LLM wrapper.

    Provider selection is env-driven via [`src/pfl/config.py`](src/pfl/config.py:1):

    - OpenAI: `PFL_OPENAI_API_KEY` (+ optional `PFL_OPENAI_MODEL`)
    - Anthropic: `PFL_ANTHROPIC_API_KEY` (+ optional `PFL_ANTHROPIC_MODEL`)

    Optionally, `PFL_LLM_BASE_URL` can point at an OpenAI-compatible gateway.
    """

    settings: Settings

    def _openai_base_url(self) -> str:
        return str(self.settings.llm_base_url) if self.settings.llm_base_url else "https://api.openai.com"

    def _openai_key_and_model(self) -> tuple[str | None, str]:
        return self.settings.openai_api_key, self.settings.openai_model

    def _anthropic_key_and_model(self) -> tuple[str | None, str]:
        return self.settings.anthropic_api_key, self.settings.anthropic_model

    async def chat_json(self, *, system: str, user: str, schema_hint: str | None = None) -> dict[str, Any]:
        prompt = user
        if schema_hint:
            prompt = f"{user}\n\nReturn ONLY valid JSON matching this schema:\n{schema_hint}\n"

        if self.settings.openai_api_key:
            return await self._chat_json_openai(system=system, prompt=prompt)
        if self.settings.anthropic_api_key:
            return await self._chat_json_anthropic(system=system, prompt=prompt)

        raise ValueError(
            "LLM is enabled but no provider key found. Set PFL_OPENAI_API_KEY or PFL_ANTHROPIC_API_KEY."
        )

    async def _chat_json_openai(self, *, system: str, prompt: str) -> dict[str, Any]:
        api_key, model = self._openai_key_and_model()
        url = self._openai_base_url().rstrip("/") + "/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }

        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()

        content = data["choices"][0]["message"]["content"]
        try:
            return _coerce_first_json_obj(content)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"LLM did not return valid JSON. Content was: {content[:500]}") from e

    async def _chat_json_anthropic(self, *, system: str, prompt: str) -> dict[str, Any]:
        api_key, model = self._anthropic_key_and_model()

        # Anthropic Messages API
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": 1024,
            "temperature": 0.2,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }

        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            data = r.json()

        # data.content is a list of blocks; for text blocks use .text
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        try:
            return _coerce_first_json_obj(text)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"LLM did not return valid JSON. Content was: {text[:500]}") from e
