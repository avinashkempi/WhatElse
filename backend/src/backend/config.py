"""Application settings and multi-key environment configuration for WhatElse."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILES = (
    Path(__file__).resolve().parents[3] / ".env",  # whatelse/.env
    Path(__file__).resolve().parents[2] / ".env",  # whatelse/backend/.env
)


def parse_csv_keys(raw: str) -> list[str]:
    """Split a comma-separated key string into clean, non-empty keys."""
    return [item.strip() for item in raw.split(",") if item.strip()]


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=[str(p) for p in _ENV_FILES if p.exists()],
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "WhatElse"
    environment: Literal["development", "production", "test"] = "development"

    # Multi-account API key strings (comma-separated)
    groq_api_keys_raw: str = Field(default="", alias="GROQ_API_KEYS")
    gemini_api_keys_raw: str = Field(default="", alias="GEMINI_API_KEYS")
    sarvam_api_keys_raw: str = Field(default="", alias="SARVAM_API_KEYS")
    elevenlabs_api_keys_raw: str = Field(default="", alias="ELEVENLABS_API_KEYS")
    hf_tokens_raw: str = Field(default="", alias="HF_TOKENS")

    # Neon Postgres
    database_url: str = Field(default="", alias="DATABASE_URL")
    database_url_unpooled: str = Field(default="", alias="DATABASE_URL_UNPOOLED")
    direct_database_url: str = Field(default="", alias="DIRECT_DATABASE_URL")

    # Speech & Observability
    groq_fast_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_FAST_MODEL")
    groq_reasoning_model: str = Field(
        default="openai/gpt-oss-120b", alias="GROQ_REASONING_MODEL"
    )
    gemini_model: str = Field(default="gemini-flash-latest", alias="GEMINI_MODEL")
    default_tts_provider: str = Field(default="edge-tts", alias="DEFAULT_TTS_PROVIDER")

    # Token Optimization & Caching
    enable_demo_cache: bool = Field(default=True, alias="ENABLE_DEMO_CACHE")
    enable_response_cache: bool = Field(default=True, alias="ENABLE_RESPONSE_CACHE")
    response_cache_ttl_seconds: int = Field(
        default=86400 * 7, alias="RESPONSE_CACHE_TTL_SECONDS"
    )
    cache_prompt_version: str = Field(default="v1", alias="CACHE_PROMPT_VERSION")
    llm_fast_max_tokens: int = Field(default=900, alias="LLM_FAST_MAX_TOKENS")
    llm_reasoning_max_tokens: int = Field(default=1400, alias="LLM_REASONING_MAX_TOKENS")
    demo_stream_step_delay_ms: int = Field(default=140, alias="DEMO_STREAM_STEP_DELAY_MS")
    observability_provider: str = Field(default="langsmith", alias="OBSERVABILITY_PROVIDER")
    langchain_tracing_v2: bool = Field(default=False, alias="LANGCHAIN_TRACING_V2")
    langchain_api_key: str = Field(default="", alias="LANGCHAIN_API_KEY")
    langchain_project: str = Field(default="whatelse-agent", alias="LANGCHAIN_PROJECT")
    langfuse_secret_key: str = Field(default="", alias="LANGFUSE_SECRET_KEY")
    langfuse_public_key: str = Field(default="", alias="LANGFUSE_PUBLIC_KEY")
    langfuse_base_url: str = Field(
        default="https://cloud.langfuse.com", alias="LANGFUSE_BASE_URL"
    )

    # HTTP / CORS
    cors_origins_raw: str = Field(
        default="http://localhost:5173", alias="CORS_ORIGINS"
    )

    @property
    def groq_api_keys(self) -> list[str]:
        return parse_csv_keys(self.groq_api_keys_raw)

    @property
    def gemini_api_keys(self) -> list[str]:
        return parse_csv_keys(self.gemini_api_keys_raw)

    @property
    def sarvam_api_keys(self) -> list[str]:
        return parse_csv_keys(self.sarvam_api_keys_raw)

    @property
    def elevenlabs_api_keys(self) -> list[str]:
        return parse_csv_keys(self.elevenlabs_api_keys_raw)

    @property
    def hf_tokens(self) -> list[str]:
        return parse_csv_keys(self.hf_tokens_raw)

    @property
    def cors_origins(self) -> list[str]:
        return parse_csv_keys(self.cors_origins_raw) or ["http://localhost:5173"]

    @property
    def effective_direct_database_url(self) -> str:
        """Return direct non-pooled Postgres URL for DDL and migrations."""
        if self.database_url_unpooled:
            return self.database_url_unpooled
        if self.direct_database_url:
            return self.direct_database_url
        if self.database_url:
            return self.database_url.replace("-pooler.", ".")
        return ""

    def provider_key_counts(self) -> dict[str, int]:
        """Return non-sensitive counts of configured keys per provider."""
        return {
            "groq": len(self.groq_api_keys),
            "gemini": len(self.gemini_api_keys),
            "sarvam": len(self.sarvam_api_keys),
            "elevenlabs": len(self.elevenlabs_api_keys),
            "huggingface": len(self.hf_tokens),
        }


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
