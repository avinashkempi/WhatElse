"""Pydantic schemas for the Freelancer 3-agent subgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ExtractedScope(BaseModel):
    """Structured facts extracted strictly from the user's spoken brief."""

    client_summary: str = Field(description="1-2 sentence overview of what the client wants.")
    deliverables: list[str] = Field(
        default_factory=list,
        description="Explicit deliverables mentioned by the user.",
    )
    tech_constraints: list[str] = Field(
        default_factory=list,
        description="Requested tech stack, platforms, integrations, or design constraints.",
    )
    timeline: str | None = Field(
        default=None,
        description="Mentioned deadline or duration, or null if not explicitly stated.",
    )
    budget: str | None = Field(
        default=None,
        description="Mentioned budget, price, or payment terms, or null if not stated.",
    )
    revision_terms: str | None = Field(
        default=None,
        description="Mentioned revision count or feedback rules, or null if not stated.",
    )
    exclusions: list[str] = Field(
        default_factory=list,
        description="Items explicitly stated as out of scope.",
    )
    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Explicit definition of done or handover criteria.",
    )
    explicit_quotes: list[str] = Field(
        default_factory=list,
        description="Short verbatim phrases from the transcript grounding the extraction.",
    )


class GapItem(BaseModel):
    """A missing requirement or ambiguity discovered during auditing."""

    field: str = Field(description="Scope area (e.g. Budget, Revision Caps, Handover).")
    question: str = Field(description="Concrete question to resolve this gap.")
    severity: Literal["critical", "recommended"] = Field(default="critical")
    why_it_matters: str = Field(description="Why leaving this undefined causes scope creep or disputes.")


class RiskFlag(BaseModel):
    """A delivery, compliance, or scope-creep risk identified by the Auditor."""

    title: str
    severity: Literal["high", "medium", "low"] = Field(default="medium")
    reason: str
    transcript_evidence: str = Field(
        default="",
        description="Phrase from the transcript (or 'Omitted from transcript').",
    )


class AuditReport(BaseModel):
    """Critic/Validator audit comparing ExtractedScope against the raw transcript."""

    verified_deliverables: list[str] = Field(
        default_factory=list,
        description="Deliverables confirmed present in the raw transcript.",
    )
    hallucinations_removed: list[str] = Field(
        default_factory=list,
        description="Any items in the draft extraction not actually supported by the raw transcript.",
    )
    missed_constraints: list[str] = Field(
        default_factory=list,
        description="Constraints or details in the raw transcript missed by the initial extraction.",
    )
    gaps: list[GapItem] = Field(default_factory=list)
    risk_flags: list[RiskFlag] = Field(default_factory=list)


class StrategistOutput(BaseModel):
    """Actionable client follow-up and clean scope summary."""

    scope_summary: str = Field(
        description="Clean, structured scope summary ready to share or review."
    )
    prioritized_questions: list[str] = Field(
        default_factory=list,
        description="Top 3-5 questions ordered from highest risk to lowest.",
    )
    whatsapp_follow_up: str = Field(
        description="Short, polite, ready-to-send WhatsApp message to clarify gaps with the client."
    )
    email_subject: str = Field(description="Concise email subject line for the client follow-up.")
    email_follow_up: str = Field(
        description="Ready-to-send email summarizing understood scope and open questions."
    )
