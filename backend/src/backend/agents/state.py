"""Shared LangGraph state and routing schemas for WhatElse."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict
from uuid import uuid4

from pydantic import BaseModel, Field

from backend.agents.validation import confirmed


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
    working_text: str
    brief_update: dict[str, Any]
    follow_up_answers: list[str]
    answered_fields: list[str]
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
    answers = {}
    for turn in follow_up_answers:
        for line in turn.splitlines():
            label, sep, value = line.partition(":")
            if sep:
                answers[label.strip().casefold()] = value.strip()
    remaining = []
    for gap in gaps:
        field = str(gap.get("field") or "").strip().casefold()
        if field in answers and not confirmed(answers[field]):
            remaining.append(gap)
            continue
        if completeness_score >= 100 and not missing_pillars:
            continue
        tokens = [t for t in field.replace("/", " ").split() if len(t) > 2]
        if field not in answers or any(t in m.casefold() for t in tokens for m in missing_pillars):
            remaining.append(gap)
    return remaining


def language_options(state: BaseAgentState) -> dict[str, Any]:
    """Keep English and legacy graph invocations unchanged."""
    context = state.get("language_context") or {}
    if any(context.get(key, "en-IN") != "en-IN" for key in ("conversation_language", "output_language")):
        return {"language_context": context}
    return {}
