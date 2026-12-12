"""Tests for /api/use-cases, /api/sessions, SSE stream/resume, and switch-use-case."""

import json
from typing import Any

from fastapi.testclient import TestClient

from backend.agents.orchestrator import build_orchestrator_graph
from backend.agents.state import RouteDecision
from backend.agents.use_cases.freelancer.schemas import (
    AuditReport,
    ExtractedScope,
    GapItem,
    StrategistOutput,
)
from backend.agents.use_cases.generic.schemas import (
    GenericFacts,
    GenericGapItem,
    GenericGapOutput,
)
from backend.config import Settings, get_settings
from backend.core.providers import LLMResult, ProviderRouter
from backend.main import create_app


class _FakeSSERouter(ProviderRouter):
    def __init__(self) -> None:
        super().__init__(settings=Settings(_env_file=None))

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
                    use_case_id="freelancer",
                    confidence=0.93,
                    reasoning="Freelancer project brief detected.",
                ),
                provider="groq",
                model="openai/gpt-oss-20b",
            )
        if structured_schema is ExtractedScope:
            human_msg = str(messages[-1].content)
            if "60k" in human_msg or "3 weeks" in human_msg:
                return LLMResult(
                    output=ExtractedScope(
                        client_summary="React e-commerce website",
                        deliverables=["Catalog", "Checkout"],
                        timeline="3 weeks",
                        budget="60k INR",
                        revision_terms="2 revisions",
                        exclusions=["Copywriting"],
                        acceptance_criteria=["Staging sign-off"],
                    ),
                    provider="groq",
                    model="openai/gpt-oss-120b",
                )
            return LLMResult(
                output=ExtractedScope(
                    client_summary="React e-commerce website",
                    deliverables=["Catalog", "Checkout"],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        if structured_schema is AuditReport:
            return LLMResult(
                output=AuditReport(
                    verified_deliverables=["Catalog", "Checkout"],
                    gaps=[
                        GapItem(
                            field="Budget",
                            question="What is the agreed budget?",
                            severity="critical",
                            why_it_matters="Avoids scope disputes.",
                        )
                    ],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        if structured_schema is StrategistOutput:
            return LLMResult(
                output=StrategistOutput(
                    scope_summary="React e-commerce scope.",
                    prioritized_questions=["Confirm milestone split?"],
                    whatsapp_follow_up="Hi! Here is our React e-commerce scope recap.",
                    email_subject="Scope Recap",
                    email_follow_up="Hello, please review the scope summary.",
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        if structured_schema is GenericFacts:
            return LLMResult(
                output=GenericFacts(
                    intent="General review",
                    detected_category="Product",
                    summary="General idea summary.",
                    key_facts=["Fact 1"],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        if structured_schema is GenericGapOutput:
            return LLMResult(
                output=GenericGapOutput(
                    missing_information=[
                        GenericGapItem(
                            field="Owner",
                            question="Who owns launch?",
                            severity="recommended",
                            why_it_matters="Clarifies accountability.",
                        )
                    ],
                    suggested_next_steps=["Confirm owner"],
                    draft_action_message="Action summary",
                    readiness_score=70,
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
            )
        raise AssertionError(f"Unexpected schema: {structured_schema}")


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    current_event = "message"
    data_lines: list[str] = []
    for line in raw_text.splitlines():
        if line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
        elif line == "" and data_lines:
            events.append((current_event, json.loads("\n".join(data_lines))))
            current_event = "message"
            data_lines = []
    if data_lines:
        events.append((current_event, json.loads("\n".join(data_lines))))
    return events


def test_sessions_sse_interrupt_resume_edit_and_switch(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    app = create_app()

    with TestClient(app) as client:
        fake_router = _FakeSSERouter()
        app.state.router = fake_router
        app.state.graph = build_orchestrator_graph(
            fake_router,
            registry=app.state.registry,
            repo=app.state.repo,
            checkpointer=app.state.checkpointer,
        )

        # 1. List use cases
        uc_res = client.get("/api/use-cases")
        assert uc_res.status_code == 200
        uc_ids = [u["id"] for u in uc_res.json()["use_cases"]]
        assert "freelancer" in uc_ids
        assert "generic" in uc_ids

        # 2. Create session
        create_res = client.post(
            "/api/sessions",
            json={"transcript": "Client wants an e-commerce site in React."},
        )
        assert create_res.status_code == 200
        session_id = create_res.json()["session"]["id"]

        # 3. Stream -> hits interrupt
        stream_res = client.post(f"/api/sessions/{session_id}/stream")
        assert stream_res.status_code == 200
        events_1 = _parse_sse_events(stream_res.text)
        names_1 = [name for name, _ in events_1]
        assert "route" in names_1
        assert "agent_step" in names_1
        assert "interrupt" in names_1
        intr_data = next(data for name, data in events_1 if name == "interrupt")
        assert intr_data["session"]["status"] == "awaiting_input"
        assert intr_data["interrupt"]["completeness_score"] == 25

        # 4. Resume -> completes Strategist
        resume_res = client.post(
            f"/api/sessions/{session_id}/resume",
            json={
                "answer": "Budget 60k INR, 3 weeks, 2 revisions, excludes copywriting, staging sign-off."
            },
        )
        assert resume_res.status_code == 200
        events_2 = _parse_sse_events(resume_res.text)
        complete_data = next(data for name, data in events_2 if name == "complete")
        assert complete_data["session"]["status"] == "completed"
        assert complete_data["session"]["completeness_score"] == 100
        assert "whatsapp_follow_up" in complete_data["session"]["structured_output"]

        # 5. Inline edit transcript
        patch_res = client.patch(
            f"/api/sessions/{session_id}",
            json={"transcript": "Client wants an e-commerce site in React (edited)."},
        )
        assert patch_res.status_code == 200
        assert "(edited)" in patch_res.json()["session"]["transcript"]

        # 6. Switch use case -> generic
        switch_res = client.post(
            f"/api/sessions/{session_id}/switch-use-case",
            json={"use_case_id": "generic"},
        )
        assert switch_res.status_code == 200
        events_3 = _parse_sse_events(switch_res.text)
        complete_3 = next(data for name, data in events_3 if name == "complete")
        assert complete_3["session"]["use_case_id"] == "generic"
        assert complete_3["session"]["structured_output"]["use_case_id"] == "generic"

        # 7. List & delete
        assert len(client.get("/api/sessions").json()["sessions"]) == 1
        assert client.delete(f"/api/sessions/{session_id}").json()["deleted"] is True

    get_settings.cache_clear()


def test_public_trace_strips_telemetry_and_consolidates_batched_answers(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    app = create_app()

    with TestClient(app) as client:
        fake_router = _FakeSSERouter()
        app.state.router = fake_router
        app.state.graph = build_orchestrator_graph(
            fake_router,
            registry=app.state.registry,
            repo=app.state.repo,
            checkpointer=app.state.checkpointer,
        )

        sid = client.post(
            "/api/sessions",
            json={"transcript": "Client wants an e-commerce site in React."},
        ).json()["session"]["id"]

        stream_res = client.post(f"/api/sessions/{sid}/stream")
        assert stream_res.status_code == 200
        events_1 = _parse_sse_events(stream_res.text)

        route_evt = next(d for name, d in events_1 if name == "route")
        assert route_evt == {"use_case_id": "freelancer"}

        step_evts = [d for name, d in events_1 if name == "agent_step"]
        assert len(step_evts) >= 2
        for step in step_evts:
            assert "provider" not in step
            assert "model" not in step
            assert "duration_ms" not in step
            assert "tools_used" not in step
            assert "details" not in step
            assert "title" in step
            assert "stage" in step

        # Resume with batched per-gap answers in one consolidated call
        resume_res = client.post(
            f"/api/sessions/{sid}/resume",
            json={
                "answers": [
                    {"field": "Budget", "question": "Budget?", "answer": "60k INR"},
                    {"field": "Timeline", "question": "Timeline?", "answer": "3 weeks"},
                ]
            },
        )
        assert resume_res.status_code == 200
        complete_data = next(
            d for name, d in _parse_sse_events(resume_res.text) if name == "complete"
        )
        assert complete_data["session"]["completeness_score"] == 100
        saved_trace = complete_data["session"]["structured_output"]["_agent_trace"]
        assert all("provider" not in s and "model" not in s and "duration_ms" not in s for s in saved_trace)

        # Empty refine fails validation cleanly
        empty_refine = client.post(f"/api/sessions/{sid}/refine", json={"follow_up": "   "})
        assert empty_refine.status_code == 422

        # Consolidated refine with batched answers
        refine_res = client.post(
            f"/api/sessions/{sid}/refine",
            json={
                "answers": [
                    {"field": "Revisions", "answer": "2 rounds max"},
                ],
                "follow_up": "Staging sign-off required",
            },
        )
        assert refine_res.status_code == 200
        refine_complete = next(
            d for name, d in _parse_sse_events(refine_res.text) if name == "complete"
        )
        follow_ups = refine_complete["session"]["structured_output"]["_follow_ups"]
        assert any("Revisions: 2 rounds max" in f for f in follow_ups)
        assert any("Staging sign-off required" in f for f in follow_ups)

    get_settings.cache_clear()
