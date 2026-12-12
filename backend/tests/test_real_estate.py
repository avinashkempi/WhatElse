"""Tests for Real Estate use case, deterministic tools, smart interrupts, and /refine."""

import json
from typing import Any

from fastapi.testclient import TestClient

from backend.agents.orchestrator import build_orchestrator_graph
from backend.agents.state import RouteDecision
from backend.agents.use_cases.freelancer.schemas import ExtractedScope
from backend.agents.use_cases.freelancer.tools import compute_freelancer_risk_metrics
from backend.agents.use_cases.generic.schemas import GenericFacts
from backend.agents.use_cases.generic.tools import score_generic_clarity
from backend.agents.use_cases.real_estate.schemas import (
    PropertyAudit,
    PropertyExtract,
    PropertyGap,
    PropertyRiskFlag,
    PropertyStrategistOutput,
)
from backend.agents.use_cases.real_estate.tools import score_property_readiness
from backend.config import Settings, get_settings
from backend.core.providers import LLMResult, ProviderRouter
from backend.main import create_app


def test_real_estate_deterministic_price_and_readiness_tools():
    extract = PropertyExtract(
        visit_intent="buying",
        property_type="Apartment",
        configuration="3 BHK",
        location="Whitefield, Bengaluru",
        asking_or_budget="1.45 Cr",
        area_sqft="1450 sq ft",
        highlights=["Corner unit"],
    )
    score, missing, metrics = score_property_readiness(extract)
    assert score == 65
    assert "RERA / Title / OC Status" in missing
    assert "Possession & Hidden Charges" in missing
    assert metrics["parsed_amount_inr"] == 14_500_000.0
    assert metrics["parsed_area_sqft"] == 1450.0
    assert metrics["price_per_sqft_inr"] == 10000.0


def test_freelancer_risk_metrics_and_generic_clarity_tools():
    risky = ExtractedScope(client_summary="Landing page", deliverables=["Hero page"])
    metrics = compute_freelancer_risk_metrics(risky)
    assert metrics["scope_creep_risk"] == "high"
    assert metrics["has_payment_anchor"] is False

    facts = GenericFacts(
        intent="Organize a meetup",
        detected_category="Event",
        summary="AI builders meetup in Indiranagar.",
        key_facts=["40 seats", "Lightning demos"],
    )
    score, missing, checks = score_generic_clarity(
        facts, "Team organizing a meetup next month with 40 seats and coffee sponsors."
    )
    assert score >= 70
    assert checks["has_timeline_or_date"] is True
    assert isinstance(missing, list)


class _FakeRealEstateRouter(ProviderRouter):
    def __init__(self) -> None:
        super().__init__(settings=Settings(_env_file=None))
        self.router_calls = 0

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * 384 for _ in texts]

    async def invoke_llm(
        self,
        messages,
        *,
        tier: str = "reasoning",
        structured_schema: type[Any] | None = None,
        temperature: float = 0.2,
    ) -> LLMResult:
        if structured_schema is RouteDecision:
            self.router_calls += 1
            return LLMResult(
                output=RouteDecision(
                    use_case_id="real_estate",
                    confidence=0.94,
                    reasoning="Apartment site visit notes detected.",
                ),
                provider="groq",
                model="openai/gpt-oss-20b",
            )
        if structured_schema is PropertyExtract:
            human = str(messages[-1].content)
            has_rera = "PRM/KA/123" in human
            return LLMResult(
                output=PropertyExtract(
                    visit_intent="buying",
                    property_type="Apartment",
                    configuration="3 BHK",
                    location="Whitefield",
                    asking_or_budget="1.45 Cr",
                    area_sqft="1450 sq ft",
                    legal_or_rera_status="RERA PRM/KA/123" if has_rera else None,
                    possession_or_availability="Dec 2026" if has_rera else None,
                    highlights=["Good natural light"],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        if structured_schema is PropertyAudit:
            return LLMResult(
                output=PropertyAudit(
                    verified_highlights=["Good natural light"],
                    gaps=[
                        PropertyGap(
                            field="RERA & OC",
                            question="Can the builder share the RERA registration number?",
                            severity="critical",
                            why_it_matters="Verifies legal project approval.",
                        )
                    ],
                    risk_flags=[
                        PropertyRiskFlag(
                            title="Unverified parking charges",
                            severity="medium",
                            reason="Extra parking cost not confirmed.",
                            transcript_evidence="Omitted from transcript",
                        )
                    ],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        if structured_schema is PropertyStrategistOutput:
            return LLMResult(
                output=PropertyStrategistOutput(
                    visit_summary="3 BHK in Whitefield at 1.45 Cr (₹10,000/sq.ft).",
                    scorecard_verdict="Strong layout; verify RERA and parking before token.",
                    prioritized_questions=["Share RERA ID and all-in cost sheet?"],
                    whatsapp_broker_message="Hi, thanks for showing the 3 BHK in Whitefield.",
                    email_subject="Site Visit Follow-Up & Cost Sheet",
                    email_follow_up="Hello, please share the RERA certificate and cost breakup.",
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        raise AssertionError(f"Unexpected schema: {structured_schema}")


def _parse_sse(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    ev = "message"
    data_lines: list[str] = []
    for line in raw_text.splitlines():
        if line.startswith("event:"):
            ev = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
        elif line == "" and data_lines:
            events.append((ev, json.loads("\n".join(data_lines))))
            ev = "message"
            data_lines = []
    if data_lines:
        events.append((ev, json.loads("\n".join(data_lines))))
    return events


def test_real_estate_stream_and_multi_turn_refine_skips_reroute(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    app = create_app()

    with TestClient(app) as client:
        fake_router = _FakeRealEstateRouter()
        app.state.router = fake_router
        app.state.graph = build_orchestrator_graph(
            fake_router,
            registry=app.state.registry,
            repo=app.state.repo,
            checkpointer=app.state.checkpointer,
        )

        # Turn 1: Real estate score=65 (>= 50), so no unnecessary interrupt!
        created = client.post(
            "/api/sessions",
            json={
                "transcript": "Visited 3 BHK in Whitefield, 1450 sq ft asking 1.45 Cr, great light."
            },
        ).json()["session"]
        sid = created["id"]

        res1 = client.post(f"/api/sessions/{sid}/stream")
        assert res1.status_code == 200
        events1 = _parse_sse(res1.text)
        complete1 = next(d for name, d in events1 if name == "complete")["session"]
        assert complete1["use_case_id"] == "real_estate"
        assert complete1["completeness_score"] == 65
        assert complete1["structured_output"]["price_metrics"]["price_per_sqft_inr"] == 10000.0
        assert len(complete1["structured_output"]["_agent_trace"]) >= 3
        assert fake_router.router_calls == 1

        # Turn 2: Multi-turn /refine locks route (0 extra router LLM calls) and updates score to 100!
        res2 = client.post(
            f"/api/sessions/{sid}/refine",
            json={"follow_up": "Builder shared RERA PRM/KA/123 and Dec 2026 possession."},
        )
        assert res2.status_code == 200
        events2 = _parse_sse(res2.text)
        complete2 = next(d for name, d in events2 if name == "complete")["session"]
        assert complete2["use_case_id"] == "real_estate"
        assert complete2["completeness_score"] == 100
        assert complete2["structured_output"]["_follow_ups"] == [
            "Builder shared RERA PRM/KA/123 and Dec 2026 possession."
        ]
        assert fake_router.router_calls == 1  # Fast-path locked active_use_case!

    get_settings.cache_clear()
