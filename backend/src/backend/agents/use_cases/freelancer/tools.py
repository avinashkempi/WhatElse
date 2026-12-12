"""Deterministic tools and pgvector memory helpers for the Freelancer subgraph."""

from __future__ import annotations

from typing import Any

from backend.agents.memory import index_session_memory, lookup_similar_sessions
from backend.agents.use_cases.freelancer.schemas import ExtractedScope
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository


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

    has_boundaries = bool(
        extracted.exclusions
        or (extracted.revision_terms and extracted.revision_terms.strip())
    )
    if has_boundaries:
        score += 15
    else:
        missing.append("Exclusions / Revision Limits")

    return score, missing


def compute_freelancer_risk_metrics(extracted: ExtractedScope) -> dict[str, Any]:
    """Compute deterministic commercial & scope-creep risk indicators."""
    unbounded_revisions = not (extracted.revision_terms and extracted.revision_terms.strip())
    unpriced = not (extracted.budget and extracted.budget.strip())
    undated = not (extracted.timeline and extracted.timeline.strip())
    no_exclusions = len(extracted.exclusions) == 0

    risk_points = (
        (30 if unpriced else 0)
        + (25 if unbounded_revisions else 0)
        + (20 if undated else 0)
        + (15 if no_exclusions else 0)
    )
    if risk_points >= 55:
        level = "high"
    elif risk_points >= 25:
        level = "medium"
    else:
        level = "low"

    return {
        "scope_creep_risk": level,
        "risk_score": risk_points,
        "deliverable_count": len(extracted.deliverables),
        "has_revision_cap": not unbounded_revisions,
        "has_payment_anchor": not unpriced,
    }


async def lookup_similar_briefs(
    router: ProviderRouter,
    repo: SessionRepository | None,
    transcript: str,
    session_id: str,
    limit: int = 2,
) -> list[dict[str, Any]]:
    """Retrieve similar past freelancer briefs from pgvector memory."""
    return await lookup_similar_sessions(
        router,
        repo,
        use_case_id="freelancer",
        query_text=transcript,
        session_id=session_id,
        limit=limit,
    )


async def index_completed_brief(
    router: ProviderRouter,
    repo: SessionRepository | None,
    *,
    session_id: str,
    summary_text: str,
) -> None:
    """Persist a completed freelancer brief summary into pgvector memory."""
    await index_session_memory(
        router,
        repo,
        session_id=session_id,
        use_case_id="freelancer",
        summary_text=summary_text,
    )
