from __future__ import annotations

from pydantic import AnyHttpUrl, Field
from pydantic.aliases import AliasChoices
from pydantic.functional_validators import BeforeValidator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Annotated


def _empty_str_to_none(v: str | None) -> str | None:
    """Normalize optional env vars.

    Pydantic treats an empty string as a value; for optional settings we want
    "" (common in .env files) to behave like "not set".
    """

    if v is None:
        return None
    v = v.strip()
    return None if v == "" else v


class Settings(BaseSettings):
    """App configuration loaded from environment variables.

    Non-negotiables:
    - `PFL_DATABASE_URL` is required (fail fast if missing)
    - LLM provider keys are read from env vars only (no hardcoding)

    Dev ergonomics:
    - We *do* load a local `.env` file if present, so tools like Alembic work
      without manually exporting env vars in every new terminal session.

    Security note:
    - `.env` is gitignored; production should inject environment variables.
    """

    model_config = SettingsConfigDict(
        env_prefix="PFL_",
        extra="ignore",
        env_file=".env",
        env_file_encoding="utf-8",
    )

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
    # Primary (preferred) env vars are prefixed via env_prefix="PFL_".
    # For convenience/compatibility, also accept unprefixed keys commonly used by SDKs.
    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("PFL_OPENAI_API_KEY", "OPENAI_API_KEY"),
    )
    openai_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("PFL_OPENAI_MODEL", "OPENAI_MODEL"),
    )

    # Anthropic removed (OpenAI-only build)
    anthropic_api_key: str | None = None
    anthropic_model: str = ""

    # Optional override for OpenAI-compatible gateways.
    llm_base_url: Annotated[AnyHttpUrl | None, BeforeValidator(_empty_str_to_none)] = None

    # --- Runtime ---
    log_level: str = "INFO"


settings = Settings()
