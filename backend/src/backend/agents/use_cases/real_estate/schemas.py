"""Pydantic schemas for the Real Estate / Site Visit 3-agent subgraph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PropertyExtract(BaseModel):
    """Facts extracted strictly from spoken site visit or property notes."""

    visit_intent: Literal["buying", "renting", "selling", "investing", "unknown"] = (
        Field(
            default="unknown",
            description="Visit intent.",
        )
    )
    property_type: str | None = Field(
        default=None,
        description="Apartment, Villa, Plot, Commercial, or null.",
    )
    configuration: str | None = Field(
        default=None,
        description="e.g. '3 BHK', 'Corner plot', or null.",
    )
    location: str | None = Field(
        default=None,
        description="Neighborhood, project, or city, or null.",
    )
    asking_or_budget: str | None = Field(
        default=None,
        description="Verbatim price, rent, or budget, or null.",
    )
    area_sqft: str | None = Field(
        default=None,
        description="Carpet or built-up sq ft, or null.",
    )
    legal_or_rera_status: str | None = Field(
        default=None,
        description="RERA ID, OC/CC, Khata/title, or null.",
    )
    possession_or_availability: str | None = Field(
        default=None,
        description="Possession date or availability, or null.",
    )
    extra_costs_mentioned: list[str] = Field(
        default_factory=list,
        description="Parking, deposit, GST, maintenance, registration.",
    )
    highlights: list[str] = Field(
        default_factory=list,
        description="Positive visit observations.",
    )
    stated_issues: list[str] = Field(
        default_factory=list,
        description="Concerns or defects noticed.",
    )
    explicit_quotes: list[str] = Field(
        default_factory=list,
        description="Short verbatim quotes grounding key numbers.",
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

    visit_summary: str = Field(description="Concise 2-3 sentence visit summary.")
    scorecard_verdict: str = Field(
        description="Deal readiness verdict and key blocker."
    )
    prioritized_questions: list[str] = Field(
        default_factory=list,
        description="Top 3-5 due-diligence questions.",
    )
    whatsapp_broker_message: str = Field(
        description="Polite WhatsApp message to broker/owner."
    )
    email_subject: str = Field(description="Concise email subject.")
    email_follow_up: str = Field(
        description="Confirmation email requesting docs & cost sheet."
    )


class ConstructionFact(BaseModel):
    key: Literal[
        "property",
        "location",
        "area",
        "budget",
        "materials",
        "labour",
        "timeline",
        "legal",
        "exclusions",
        "payment",
        "details",
        "costs",
        "observations",
    ]
    value: str = Field(
        max_length=600, description="English fact, including subject and negation"
    )
    kannada: str = Field(
        max_length=600, description="Same fact in Kannada with identical digits"
    )
    status: Literal["confirmed", "unconfirmed", "conflicting", "removed"]


class ConstructionUpdate(BaseModel):
    changes: list[ConstructionFact] = Field(min_length=1, max_length=16)
