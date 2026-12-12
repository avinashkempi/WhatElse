"""Pydantic schemas for the Real Estate / Site Visit 3-agent subgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PropertyExtract(BaseModel):
    """Facts extracted strictly from spoken site visit or property notes."""

    visit_intent: Literal["buying", "renting", "selling", "investing", "unknown"] = Field(
        default="unknown",
        description="Whether the user is buying, renting, selling, or investing.",
    )
    property_type: str | None = Field(
        default=None,
        description="e.g. Apartment, Villa, Plot, Commercial office, or null.",
    )
    configuration: str | None = Field(
        default=None,
        description="e.g. '3 BHK', '2400 sq ft', 'Corner plot', or null.",
    )
    location: str | None = Field(
        default=None,
        description="Neighborhood, project name, or city mentioned, or null.",
    )
    asking_or_budget: str | None = Field(
        default=None,
        description="Asking price, monthly rent, or user budget verbatim (e.g. '1.35 Cr', '45k/mo').",
    )
    area_sqft: str | None = Field(
        default=None,
        description="Carpet or super built-up area mentioned (e.g. '1450 sq ft'), or null.",
    )
    legal_or_rera_status: str | None = Field(
        default=None,
        description="Mentioned RERA ID, OC/CC, khata/title status, or null if unverified.",
    )
    possession_or_availability: str | None = Field(
        default=None,
        description="Ready-to-move, possession date, or move-in timeline, or null.",
    )
    extra_costs_mentioned: list[str] = Field(
        default_factory=list,
        description="Maintenance, parking, deposit, registration, or club charges mentioned.",
    )
    highlights: list[str] = Field(
        default_factory=list,
        description="Positive observations from the visit (light, ventilation, amenities, metro).",
    )
    stated_issues: list[str] = Field(
        default_factory=list,
        description="Concerns or defects noticed (seepage, traffic noise, narrow road).",
    )
    explicit_quotes: list[str] = Field(
        default_factory=list,
        description="Short verbatim quotes grounding key numbers and claims.",
    )


class PropertyGap(BaseModel):
    """A missing check or unverified legal/cost detail from the site visit."""

    field: str
    question: str
    severity: Literal["critical", "recommended"] = Field(default="critical")
    why_it_matters: str


class PropertyRiskFlag(BaseModel):
    """A legal, structural, or financial red flag identified by the Site Auditor."""

    title: str
    severity: Literal["high", "medium", "low"] = Field(default="medium")
    reason: str
    transcript_evidence: str = Field(default="")


class PropertyAudit(BaseModel):
    """Critic cross-check comparing PropertyExtract against the raw site-visit transcript."""

    verified_highlights: list[str] = Field(default_factory=list)
    hallucinations_removed: list[str] = Field(default_factory=list)
    missed_details: list[str] = Field(default_factory=list)
    gaps: list[PropertyGap] = Field(default_factory=list)
    risk_flags: list[PropertyRiskFlag] = Field(default_factory=list)


class PropertyStrategistOutput(BaseModel):
    """Final verdict, broker/seller questions, and ready-to-send WhatsApp message."""

    visit_summary: str = Field(description="Concise 2-3 sentence summary of the property visit.")
    scorecard_verdict: str = Field(
        description="Short verdict on deal readiness and biggest due-diligence blocker."
    )
    prioritized_questions: list[str] = Field(
        default_factory=list,
        description="Top 3-5 due-diligence questions for the broker, builder, or owner.",
    )
    whatsapp_broker_message: str = Field(
        description="Polite, structured WhatsApp message to send to the broker or owner."
    )
    email_subject: str = Field(description="Subject line for written confirmation email.")
    email_follow_up: str = Field(
        description="Structured confirmation email requesting documents and cost breakup."
    )
