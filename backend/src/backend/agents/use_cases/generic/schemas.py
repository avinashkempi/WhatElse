"""Pydantic schemas for the Generic Universal Gap Finder subgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class GenericFacts(BaseModel):
    """Structured extraction for any general spoken note, idea, or plan."""

    intent: str = Field(description="Core goal or intent behind what the user spoke.")
    detected_category: str = Field(
        description="Short category label (e.g. 'Product Idea', 'Event Plan', 'Decision', 'Operations')."
    )
    summary: str = Field(description="Concise 2-sentence summary of the spoken input.")
    key_facts: list[str] = Field(
        default_factory=list,
        description="Concrete facts, decisions, people, or constraints explicitly stated.",
    )
    assumptions_detected: list[str] = Field(
        default_factory=list,
        description="Implicit assumptions the user is making without confirming details.",
    )


class GenericGapItem(BaseModel):
    """A missing detail or unanswered question in a general note or idea."""

    field: str
    question: str
    severity: Literal["critical", "recommended"] = Field(default="recommended")
    why_it_matters: str


class GenericGapOutput(BaseModel):
    """Structured Universal Gap Finder response."""

    missing_information: list[GenericGapItem] = Field(default_factory=list)
    suggested_next_steps: list[str] = Field(default_factory=list)
    draft_action_message: str = Field(
        description="A concise, ready-to-use summary or action message the user can copy/share."
    )
    readiness_score: int = Field(
        ge=0,
        le=100,
        description="Estimated clarity/readiness score from 0 to 100 based on provided details.",
    )
