"""Structured logging and LangSmith / Langfuse observability setup."""

import os
from typing import Any

import structlog

from backend.config import Settings


def configure_logging() -> None:
    """Configure structlog for readable console/JSON logging."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(20),  # INFO
    )


def configure_observability(settings: Settings) -> str:
    """Propagate tracing env vars for LangSmith or Langfuse and return active provider."""
    provider = settings.observability_provider.strip().lower()

    if "langfuse" in provider and settings.langfuse_public_key and settings.langfuse_secret_key:
        os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
        os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
        os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_base_url)
        return "langfuse"

    if settings.langchain_api_key:
        os.environ["LANGCHAIN_TRACING_V2"] = "true" if settings.langchain_tracing_v2 else "false"
        os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
        os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
        return "langsmith"

    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    return "none"


def build_langchain_callbacks(settings: Settings) -> list[Any]:
    """Return optional LangChain callback handlers (e.g. Langfuse) for graph runs."""
    provider = settings.observability_provider.strip().lower()
    if "langfuse" in provider and settings.langfuse_public_key and settings.langfuse_secret_key:
        try:
            from langfuse.langchain import CallbackHandler

            return [CallbackHandler()]
        except ImportError:
            return []
    return []
