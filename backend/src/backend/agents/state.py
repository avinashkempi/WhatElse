"""Shared LangGraph state and routing schemas for WhatElse."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict
from uuid import uuid4

from pydantic import BaseModel, Field


def make_agent_event(agent: str, label: str, **meta: Any) -> dict[str, Any]:
    """Create a uniquely identified agent trace event for SSE & state logs."""
    return {"event_id": uuid4().hex[:10], "agent": agent, "label": label, **meta}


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
        description="Registered use_case_id that best matches the spoken input (e.g. 'freelancer' or 'generic')."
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
    transcript: str
    follow_up_answers: list[str]
    override_use_case: str | None
    active_use_case: str | None

    route_use_case: str
    route_confidence: float
    route_reasoning: str

    completeness_score: int
    missing_gaps: list[dict[str, Any]]
    clarifying_questions: list[str]
    structured_output: dict[str, Any]
    agent_events: Annotated[list[dict[str, Any]], merge_agent_events]


def combined_transcript(state: BaseAgentState) -> str:
    """Combine original spoken transcript with any follow-up answers."""
    base = (state.get("transcript") or "").strip()
    answers = [a.strip() for a in (state.get("follow_up_answers") or []) if a.strip()]
    if not answers:
        return base
    joined = "\n".join(f"- {ans}" for ans in answers)
    return f"{base}\n\nFollow-up clarifications from user:\n{joined}"
