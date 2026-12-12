"""Pydantic schemas for the Generic Universal Gap Finder subgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class GenericFacts(BaseModel):
    """Structured extraction for any general spoken note, idea, or plan."""

    intent: str = Field(description="Core goal behind user input.")
    detected_category: str = Field(description="Short category label.")
    summary: str = Field(description="Concise 2-sentence summary.")
    key_facts: list[str] = Field(
        default_factory=list,
        description="Explicit facts, decisions, or constraints.",
    )
    assumptions_detected: list[str] = Field(
        default_factory=list,
        description="Unconfirmed implicit assumptions.",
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
    draft_action_message: str = Field(description="Concise shareable summary/action note.")
    readiness_score: int = Field(
        ge=0,
        le=100,
        description="Clarity/readiness score (0-100).",
    )
