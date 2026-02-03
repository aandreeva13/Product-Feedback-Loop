from __future__ import annotations

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration loaded from environment variables.

    Non-negotiables:
    - `PFL_DATABASE_URL` is required (fail fast if missing)
    - LLM provider keys are read from env vars only (no hardcoding)

    Notes:
    This does not auto-load a `.env` file to avoid accidental secret loading in
    environments where `.env` shouldn't be used.
    """

    model_config = SettingsConfigDict(env_prefix="PFL_", extra="ignore")

    # --- Database ---
    database_url: str = Field(
        ...,  # required (fail fast)
        description="Database URL (required). Set via PFL_DATABASE_URL.",
    )

    # --- External APIs ---
    tavily_api_key: str | None = None

    # --- Pipeline flags ---
    use_llm: bool = False
    top_themes: int = 5
    item_limit: int = 10

    # --- LLM provider selection (choose one; wrapper is in connectors/llm_client.py) ---
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"

    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-3-5-sonnet-latest"

    # Optional override for OpenAI-compatible gateways.
    llm_base_url: AnyHttpUrl | None = None

    # --- Runtime ---
    log_level: str = "INFO"


settings = Settings()
