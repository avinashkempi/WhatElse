"""Phase 3 tests for Orchestrator routing, Freelancer interrupt/resume, Generic fallback, and tools."""

from typing import Any

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from backend.agents.orchestrator import build_orchestrator_graph
from backend.agents.registry import UseCaseSpec, build_default_registry
from backend.agents.state import BaseAgentState, RouteDecision
from backend.agents.use_cases.freelancer.schemas import (
    AuditReport,
    ExtractedScope,
    GapItem,
    RiskFlag,
    StrategistOutput,
)
from backend.agents.use_cases.freelancer.tools import score_scope_completeness
from backend.agents.use_cases.generic.schemas import (
    GenericFacts,
    GenericGapItem,
    GenericGapOutput,
)
from backend.config import Settings
from backend.core.providers import LLMResult, ProviderRouter


def test_deterministic_completeness_scorer():
    minimal = ExtractedScope(
        client_summary="E-commerce website",
        deliverables=["Product catalog", "Checkout page"],
    )
    score, missing = score_scope_completeness(minimal)
    assert score == 25
    assert "Budget & Payment Terms" in missing
    assert "Timeline" in missing

    complete = ExtractedScope(
        client_summary="E-commerce website",
        deliverables=["Product catalog", "Checkout page"],
        timeline="3 weeks",
        budget="60,000 INR (50% advance)",
        revision_terms="2 rounds of UI revisions",
        exclusions=["Copywriting"],
        acceptance_criteria=["Mobile responsive Lighthouse >= 90"],
    )
    full_score, full_missing = score_scope_completeness(complete)
    assert full_score == 100
    assert full_missing == []


class FakeOrchestratorRouter(ProviderRouter):
    """Deterministic fake router returning schema-matched outputs for graph tests."""

    def __init__(self, *, route_id: str = "freelancer", confidence: float = 0.92) -> None:
        super().__init__(settings=Settings(_env_file=None))
        self.route_id = route_id
        self.confidence = confidence
        self.extract_calls = 0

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
            return LLMResult(
                output=RouteDecision(
                    use_case_id=self.route_id,
                    confidence=self.confidence,
                    reasoning="Test route match.",
                ),
                provider="groq",
                model="openai/gpt-oss-20b",
            )

        if structured_schema is ExtractedScope:
            self.extract_calls += 1
            human_msg = str(messages[-1].content)
            if "60k" in human_msg or "3 weeks" in human_msg:
                return LLMResult(
                    output=ExtractedScope(
                        client_summary="React e-commerce website with checkout.",
                        deliverables=["Product catalog", "Stripe checkout"],
                        timeline="3 weeks",
                        budget="60k INR",
                        revision_terms="2 revisions",
                        exclusions=["Copywriting"],
                        acceptance_criteria=["Staging sign-off"],
                        explicit_quotes=["60k INR", "3 weeks", "2 revisions"],
                    ),
                    provider="groq",
                    model="openai/gpt-oss-120b",
                )
            return LLMResult(
                output=ExtractedScope(
                    client_summary="React e-commerce website.",
                    deliverables=["Product catalog", "Checkout flow"],
                    explicit_quotes=["e-commerce site in React"],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )

        if structured_schema is AuditReport:
            return LLMResult(
                output=AuditReport(
                    verified_deliverables=["Product catalog", "Checkout flow"],
                    hallucinations_removed=[],
                    missed_constraints=[],
                    gaps=[
                        GapItem(
                            field="Budget & Payment Terms",
                            question="What is the agreed fee and milestone split?",
                            severity="critical",
                            why_it_matters="Prevents payment disputes.",
                        )
                    ],
                    risk_flags=[
                        RiskFlag(
                            title="Uncapped revisions",
                            severity="high",
                            reason="No revision limit stated initially.",
                            transcript_evidence="Omitted from transcript",
                        )
                    ],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )

        if structured_schema is StrategistOutput:
            return LLMResult(
                output=StrategistOutput(
                    scope_summary="React e-commerce build with 3-week delivery and 2 revision rounds.",
                    prioritized_questions=["Confirm 50% advance milestone before kickoff?"],
                    whatsapp_follow_up="Hi! Quick recap: React e-commerce site, 3 weeks, 60k INR, 2 revisions.",
                    email_subject="Project Scope & Next Steps",
                    email_follow_up="Hello, here is the agreed scope summary for your review.",
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )

        if structured_schema is GenericFacts:
            return LLMResult(
                output=GenericFacts(
                    intent="Plan a weekend hackathon",
                    detected_category="Event Plan",
                    summary="Organizing a 48-hour community hackathon next month.",
                    key_facts=["Weekend event", "Next month"],
                    assumptions_detected=["Venue Wi-Fi capacity assumed"],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )

        if structured_schema is GenericGapOutput:
            return LLMResult(
                output=GenericGapOutput(
                    missing_information=[
                        GenericGapItem(
                            field="Budget & Sponsors",
                            question="What is the venue and prize budget?",
                            severity="critical",
                            why_it_matters="Determines venue size and catering.",
                        )
                    ],
                    suggested_next_steps=["Confirm venue capacity", "Draft sponsor outreach"],
                    draft_action_message="Hackathon plan recap + open questions on venue and budget.",
                    readiness_score=55,
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )

        raise AssertionError(f"Unexpected schema: {structured_schema}")


@pytest.mark.asyncio
async def test_freelancer_interrupt_and_resume_cycle():
    router = FakeOrchestratorRouter(route_id="freelancer", confidence=0.92)
    graph = build_orchestrator_graph(router, checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-free-1"}}

    # Step 1: Incomplete brief triggers interrupt()
    first = await graph.ainvoke(
        {
            "session_id": "sess-1",
            "thread_id": "thread-free-1",
            "transcript": "Client wants an e-commerce site in React.",
        },
        config=config,
    )
    assert "__interrupt__" in first
    interrupt_payload = first["__interrupt__"][0].value
    assert interrupt_payload["type"] == "clarification_needed"
    assert interrupt_payload["completeness_score"] == 25
    assert len(interrupt_payload["questions"]) == 1

    # Step 2: Resume with missing details -> re-extracts (100%) and completes Strategist
    resumed = await graph.ainvoke(
        Command(
            resume={
                "answer": "Budget is 60k INR, 3 weeks, 2 revisions, excludes copywriting, staging sign-off."
            }
        ),
        config=config,
    )
    assert "__interrupt__" not in resumed
    assert resumed["route_use_case"] == "freelancer"
    assert resumed["completeness_score"] == 100
    assert "whatsapp_follow_up" in resumed["structured_output"]
    agents_ran = [e["agent"] for e in resumed["agent_events"]]
    assert agents_ran.count("orchestrator") == 1
    assert "freelancer_extractor" in agents_ran
    assert "freelancer_gap_auditor" in agents_ran
    assert "freelancer_strategist" in agents_ran


@pytest.mark.asyncio
async def test_generic_fallback_on_low_confidence():
    router = FakeOrchestratorRouter(route_id="freelancer", confidence=0.45)
    graph = build_orchestrator_graph(router, checkpointer=MemorySaver())
    config = {"configurable": {"thread_id": "thread-gen-1"}}

    out = await graph.ainvoke(
        {
            "session_id": "sess-2",
            "thread_id": "thread-gen-1",
            "transcript": "Thinking about organizing a weekend hackathon next month.",
        },
        config=config,
    )
    assert out["route_use_case"] == "generic"
    assert out["structured_output"]["detected_category"] == "Event Plan"
    assert out["completeness_score"] == 55


@pytest.mark.asyncio
async def test_manual_override_and_plugin_extensibility():
    registry = build_default_registry()

    def build_police_stub(router_arg, repo_arg=None):
        del router_arg, repo_arg

        async def police_node(state: BaseAgentState) -> dict[str, Any]:
            return {
                "completeness_score": 80,
                "structured_output": {"use_case_id": "police_officer", "summary": "Patrol log"},
                "agent_events": [{"agent": "police_log", "label": "Structuring Patrol Note"}],
            }

        sg = StateGraph(BaseAgentState)
        sg.add_node("police_node", police_node)
        sg.add_edge(START, "police_node")
        sg.add_edge("police_node", END)
        return sg.compile()

    registry.register(
        UseCaseSpec(
            id="police_officer",
            title="Police Patrol Log",
            description="Field incident and patrol notes.",
            confidence_threshold=0.75,
            build_subgraph=build_police_stub,
        )
    )

    router = FakeOrchestratorRouter(route_id="generic", confidence=0.2)
    graph = build_orchestrator_graph(router, registry=registry, checkpointer=MemorySaver())
    out = await graph.ainvoke(
        {
            "session_id": "sess-3",
            "thread_id": "thread-pol-1",
            "transcript": "Patrol sector 4 log",
            "override_use_case": "police_officer",
        },
        config={"configurable": {"thread_id": "thread-pol-1"}},
    )
    assert out["route_use_case"] == "police_officer"
    assert out["route_confidence"] == 1.0
    assert out["structured_output"]["use_case_id"] == "police_officer"
