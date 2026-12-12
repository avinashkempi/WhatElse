"""Shared pgvector memory retrieval and indexing across all use-case plugins."""

from __future__ import annotations

from typing import Any

import httpx
import psycopg
import structlog

from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository

logger = structlog.get_logger(__name__)


async def lookup_similar_sessions(
    router: ProviderRouter,
    repo: SessionRepository | None,
    *,
    use_case_id: str,
    query_text: str,
    session_id: str,
    limit: int = 2,
) -> list[dict[str, Any]]:
    """Retrieve similar past sessions for the same use case via pgvector (best-effort)."""
    if repo is None or repo.pool is None or not query_text.strip():
        return []
    try:
        vectors = await router.embed_texts([query_text[:1500]])
        if not vectors:
            return []
        return await repo.search_similar_chunks(
            use_case_id=use_case_id,
            query_embedding=vectors[0],
            exclude_session_id=session_id,
            limit=limit,
        )
    except (RuntimeError, psycopg.Error, httpx.HTTPError, ValueError, OSError) as exc:
        logger.warning("memory_lookup_skipped", use_case_id=use_case_id, error=str(exc)[:160])
        return []


async def index_session_memory(
    router: ProviderRouter,
    repo: SessionRepository | None,
    *,
    session_id: str,
    use_case_id: str,
    summary_text: str,
) -> None:
    """Persist a completed session summary into pgvector memory (best-effort)."""
    if repo is None or repo.pool is None or not summary_text.strip():
        return
    try:
        vectors = await router.embed_texts([summary_text[:1500]])
        if vectors:
            await repo.upsert_knowledge_chunk(
                session_id=session_id,
                use_case_id=use_case_id,
                content=summary_text[:2000],
                embedding=vectors[0],
            )
    except (RuntimeError, psycopg.Error, httpx.HTTPError, ValueError, OSError) as exc:
        logger.warning("memory_index_skipped", use_case_id=use_case_id, error=str(exc)[:160])
