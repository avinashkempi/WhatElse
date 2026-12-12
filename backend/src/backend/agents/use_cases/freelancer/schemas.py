"""Pydantic schemas for the Freelancer 3-agent subgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ExtractedScope(BaseModel):
    """Structured facts extracted strictly from the user's spoken brief."""

    client_summary: str = Field(description="1-2 sentence client need overview.")
    deliverables: list[str] = Field(
        default_factory=list,
        description="Explicitly stated deliverables.",
    )
    tech_constraints: list[str] = Field(
        default_factory=list,
        description="Requested tech stack, platforms, or integrations.",
    )
    timeline: str | None = Field(
        default=None,
        description="Stated deadline/duration, or null.",
    )
    budget: str | None = Field(
        default=None,
        description="Stated budget, price, or payment terms, or null.",
    )
    revision_terms: str | None = Field(
        default=None,
        description="Stated revision cap/feedback rules, or null.",
    )
    exclusions: list[str] = Field(
        default_factory=list,
        description="Explicitly excluded items.",
    )
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Stated handover or sign-off criteria.",
    )
    explicit_quotes: list[str] = Field(
        default_factory=list,
        description="Short verbatim phrases grounding key claims.",
    )


class GapItem(BaseModel):
    """A missing requirement or ambiguity discovered during auditing."""

    field: str = Field(description="Scope area.")
    question: str = Field(description="Question to resolve gap.")
    severity: Literal["critical", "recommended"] = Field(default="critical")
    why_it_matters: str = Field(description="Scope-creep or dispute risk.")


class RiskFlag(BaseModel):
    """A delivery, compliance, or scope-creep risk identified by the Auditor."""

    title: str
    severity: Literal["high", "medium", "low"] = Field(default="medium")
    reason: str
    transcript_evidence: str = Field(
        default="",
        description="Transcript phrase or 'Omitted from transcript'.",
    )


class AuditReport(BaseModel):
    """Critic/Validator audit comparing ExtractedScope against the raw transcript."""

    verified_deliverables: list[str] = Field(
        default_factory=list,
        description="Deliverables confirmed in transcript.",
    )
    hallucinations_removed: list[str] = Field(
        default_factory=list,
        description="Unsupported claims removed from draft.",
    )
    missed_constraints: list[str] = Field(
        default_factory=list,
        description="Transcript details missed initially.",
    )
    gaps: list[GapItem] = Field(default_factory=list)
    risk_flags: list[RiskFlag] = Field(default_factory=list)


class StrategistOutput(BaseModel):
    """Actionable client follow-up and clean scope summary."""

    scope_summary: str = Field(description="Concise structured scope summary.")
    prioritized_questions: list[str] = Field(
        default_factory=list,
        description="Top 3-5 questions ordered by risk.",
    )
    whatsapp_follow_up: str = Field(description="Concise, polite WhatsApp follow-up.")
    email_subject: str = Field(description="Concise email subject.")
    email_follow_up: str = Field(description="Client follow-up email.")
