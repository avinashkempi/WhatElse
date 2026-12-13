"""Shared LangGraph state and routing schemas for WhatElse."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict
from uuid import uuid4

from pydantic import BaseModel, Field


def make_agent_event(
    agent: str,
    label: str,
    *,
    role: str = "",
    summary: str = "",
    tools_used: list[str] | None = None,
    duration_ms: int | None = None,
    details: dict[str, Any] | None = None,
    **meta: Any,
) -> dict[str, Any]:
    """Create a uniquely identified, inspectable agent trace event for SSE & UI."""
    evt: dict[str, Any] = {
        "event_id": uuid4().hex[:10],
        "agent": agent,
        "label": label,
    }
    if role:
        evt["role"] = role
    if summary:
        evt["summary"] = summary
    if tools_used:
        evt["tools_used"] = tools_used
    if duration_ms is not None:
        evt["duration_ms"] = duration_ms
    if details:
        evt["details"] = details
    evt.update(meta)
    return evt


def merge_agent_events(
    existing: list[dict[str, Any]] | None,
    incoming: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Deduplicating reducer for agent_events across parent and nested subgraphs."""
    result = list(existing or [])
    seen = {item.get("event_id") for item in result if item.get("event_id")}
    for item in incoming or []:
        eid = item.get("event_id")
        if eid and eid in seen:
            continue
        if eid:
            seen.add(eid)
        result.append(item)
    return result


class RouteDecision(BaseModel):
    """Structured routing output produced by the Orchestrator classifier."""

    use_case_id: str = Field(
        description=(
            "Registered use_case_id that best matches the spoken input "
            "(e.g. 'freelancer', 'real_estate', or 'generic')."
        )
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0.",
    )
    reasoning: str = Field(
        description="Brief 1-sentence justification for selecting this use case."
    )


class BaseAgentState(TypedDict, total=False):
    """Shared state passed across the Orchestrator and use-case subgraphs."""

    session_id: str
    thread_id: str
    language_context: dict[str, Any]
    transcript: str
    follow_up_answers: list[str]
    override_use_case: str | None
    active_use_case: str | None
    is_refine: bool
    prior_output: dict[str, Any]
    skip_memory_index: bool

    route_use_case: str
    route_confidence: float
    route_reasoning: str

    completeness_score: int
    missing_gaps: list[dict[str, Any]]
    clarifying_questions: list[str]
    structured_output: dict[str, Any]
    agent_events: Annotated[list[dict[str, Any]], merge_agent_events]


def combined_transcript(state: BaseAgentState) -> str:
    """Combine original spoken transcript with accumulated follow-up turns."""
    base = (state.get("transcript") or "").strip()
    answers = [a.strip() for a in (state.get("follow_up_answers") or []) if a.strip()]
    if not answers:
        return base
    joined = "\n".join(f"- {ans}" for ans in answers)
    return f"{base}\n\nFollow-up updates & clarifications from user:\n{joined}"


def compact_json(data: Any) -> str:
    """Serialize JSON compactly without indentation to minimize prompt tokens."""
    import json

    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)


def prune_resolved_gaps(
    gaps: list[dict[str, Any]],
    *,
    completeness_score: int,
    missing_pillars: list[str],
    follow_up_answers: list[str],
) -> list[dict[str, Any]]:
    """Deterministically drop gaps resolved by follow-up answers without an extra LLM call."""
    if completeness_score >= 100 and not missing_pillars:
        return []
    answers_text = " ".join(follow_up_answers).lower()
    missing_lower = " ".join(missing_pillars).lower()
    remaining: list[dict[str, Any]] = []
    for gap in gaps:
        field = str(gap.get("field") or "").strip()
        field_tokens = [tok for tok in field.lower().replace("/", " ").split() if len(tok) > 2]
        explicitly_answered = f"{field.lower()}:" in answers_text
        if explicitly_answered:
            continue
        if field_tokens and any(tok in answers_text for tok in field_tokens) and not any(
            tok in missing_lower for tok in field_tokens
        ):
            continue
        remaining.append(gap)
    return remaining


def language_options(state: BaseAgentState) -> dict[str, Any]:
    """Keep English and legacy graph invocations unchanged."""
    context = state.get("language_context") or {}
    if any(context.get(key, "en-IN") != "en-IN" for key in ("conversation_language", "output_language")):
        return {"language_context": context}
    return {}
