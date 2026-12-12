"""Deterministic tools and pgvector memory helpers for the Freelancer subgraph."""

from __future__ import annotations

from typing import Any

import structlog

from backend.agents.use_cases.freelancer.schemas import ExtractedScope
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository

logger = structlog.get_logger(__name__)


def score_scope_completeness(extracted: ExtractedScope) -> tuple[int, list[str]]:
    """Deterministically score scope readiness (0-100) across 5 mandatory pillars."""
    score = 0
    missing: list[str] = []

    if extracted.deliverables:
        score += 25
    else:
        missing.append("Deliverables")

    if extracted.timeline and extracted.timeline.strip():
        score += 20
    else:
        missing.append("Timeline")

    if extracted.budget and extracted.budget.strip():
        score += 25
    else:
        missing.append("Budget & Payment Terms")

    if extracted.acceptance_criteria:
        score += 15
    else:
        missing.append("Acceptance Criteria")

    has_boundaries = bool(extracted.exclusions or (extracted.revision_terms and extracted.revision_terms.strip()))
    if has_boundaries:
        score += 15
    else:
        missing.append("Exclusions / Revision Limits")

    return score, missing


async def lookup_similar_briefs(
    router: ProviderRouter,
    repo: SessionRepository | None,
    transcript: str,
    session_id: str,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Retrieve similar past freelancer briefs from pgvector memory (best-effort)."""
    if repo is None or repo.pool is None or not transcript.strip():
        return []
    try:
        vectors = await router.embed_texts([transcript[:1500]])
        if not vectors:
            return []
        return await repo.search_similar_chunks(
            use_case_id="freelancer",
            query_embedding=vectors[0],
            exclude_session_id=session_id,
            limit=limit,
        )
    except Exception as exc:  # noqa: BLE001 — memory lookup must never crash the agent
        logger.warning("past_brief_lookup_skipped", error=str(exc)[:160])
        return []


async def index_completed_brief(
    router: ProviderRouter,
    repo: SessionRepository | None,
    *,
    session_id: str,
    summary_text: str,
) -> None:
    """Persist a completed freelancer brief summary into pgvector memory (best-effort)."""
    if repo is None or repo.pool is None or not summary_text.strip():
        return
    try:
        vectors = await router.embed_texts([summary_text[:1500]])
        if vectors:
            await repo.upsert_knowledge_chunk(
                session_id=session_id,
                use_case_id="freelancer",
                content=summary_text[:2000],
                embedding=vectors[0],
            )
    except Exception as exc:  # noqa: BLE001 — indexing is best-effort
        logger.warning("past_brief_index_skipped", error=str(exc)[:160])
