"""Plugin-style use-case registry for WhatElse."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class UseCaseSpec:
    """Metadata and subgraph builder for a registered use case."""

    id: str
    title: str
    description: str
    examples: list[str] = field(default_factory=list)
    confidence_threshold: float = 0.75
    build_subgraph: Callable[..., Any] | None = None
    normalize_updates: Callable[[dict], None] | None = None
    matches_note: Callable[[str], bool] | None = None
    brief_metrics: Callable[[dict[str,str]], dict] | None = None
    extract_terms: Callable[[str], dict[str, tuple[str,str]]] | None = None
    brief_fields: dict[str, tuple[str, str, str, str]] = field(default_factory=dict)


class UseCaseRegistry:
    """Maps use_case_id -> UseCaseSpec for dynamic routing and subgraph dispatch."""

    def __init__(self) -> None:
        self._specs: dict[str, UseCaseSpec] = {}

    def register(self, spec: UseCaseSpec) -> None:
        """Register or replace a use-case specification."""
        self._specs[spec.id] = spec

    def get(self, use_case_id: str) -> UseCaseSpec | None:
        """Return UseCaseSpec for an ID, or None if not registered."""
        return self._specs.get(use_case_id)

    def has(self, use_case_id: str) -> bool:
        """Return True if use_case_id is registered."""
        return use_case_id in self._specs

    def list_specs(self) -> list[UseCaseSpec]:
        """Return all registered use-case specs."""
        return list(self._specs.values())

    def list_metadata(self) -> list[dict[str, Any]]:
        """Return metadata descriptions for the API & UI."""
        return [
            {
                "id": spec.id,
                "title": spec.title,
                "description": spec.description,
                "examples": spec.examples,
                "confidence_threshold": spec.confidence_threshold,
            }
            for spec in self._specs.values()
        ]

    def list_compact_metadata(self) -> list[dict[str, Any]]:
        """Return token-lean metadata for the Orchestrator router prompt."""
        return [
            {
                "id": spec.id,
                "description": spec.description,
                "threshold": spec.confidence_threshold,
            }
            for spec in self._specs.values()
        ]


def build_default_registry() -> UseCaseRegistry:
    """Create the default registry with 'freelancer', 'real_estate', and 'generic'."""
    from backend.agents.use_cases.freelancer.graph import build_freelancer_subgraph
    from backend.agents.use_cases.freelancer.tools import (
        BRIEF_FIELDS as freelancer_fields,
    )
    from backend.agents.use_cases.freelancer.tools import brief_metrics as scope_metrics
    from backend.agents.use_cases.freelancer.tools import (
        explicit_terms,
        normalize_updates,
        project_note,
    )
    from backend.agents.use_cases.generic.graph import build_generic_subgraph
    from backend.agents.use_cases.generic.tools import BRIEF_FIELDS as generic_fields
    from backend.agents.use_cases.real_estate.graph import build_real_estate_subgraph
    from backend.agents.use_cases.real_estate.tools import (
        BRIEF_FIELDS as real_estate_fields,
    )
    from backend.agents.use_cases.real_estate.tools import (
        brief_metrics as property_metrics,
    )
    registry = UseCaseRegistry()
    registry.register(
        UseCaseSpec(
            id="freelancer",
            brief_fields=freelancer_fields,
            extract_terms=explicit_terms,
            matches_note=project_note,
            normalize_updates=normalize_updates,
            brief_metrics=scope_metrics,
            title="Freelancer Brief",
            description=(
                "Client project briefs, freelance software/design/consulting scopes, "
                "deliverables, quotes, budgets, timelines, revision limits, or post-call recaps."
            ),
            examples=[
                "Client wants an e-commerce website in 3 weeks for 50k with mobile responsiveness.",
                "Met a startup founder who needs a brand identity and Webflow landing page.",
            ],
            confidence_threshold=0.75,
            build_subgraph=build_freelancer_subgraph,
        )
    )
    registry.register(
        UseCaseSpec(
            id="real_estate",
            brief_fields=real_estate_fields,
            brief_metrics=property_metrics,
            title="Real Estate & Construction",
            description=(
                "Contractor house construction, material and labour budgets, apartment, villa, plot, or commercial property site visits, rent or purchase "
                "evaluations, broker pitches, RERA/OC/title checks, sq.ft pricing, and hidden fees."
            ),
            examples=[
                "Visited a 3 BHK in Whitefield, 1450 sq ft asking 1.35 Cr, builder says possession in Dec.",
                "Saw a 2 BHK rental in Indiranagar for 45k/month, 6 months deposit, parking extra.",
            ],
            confidence_threshold=0.72,
            build_subgraph=build_real_estate_subgraph,
        )
    )
    registry.register(
        UseCaseSpec(
            id="generic",
            brief_fields=generic_fields,
            title="Universal Gap Finder",
            description=(
                "Fallback for any general spoken note, brainstorm, decision, plan, or request "
                "that does not match a specialized domain use case."
            ),
            examples=[
                "Thinking about launching a weekend podcast with two friends.",
                "Need to organize our team offsite next month in Goa.",
            ],
            confidence_threshold=0.0,
            build_subgraph=build_generic_subgraph,
        )
    )
    return registry
