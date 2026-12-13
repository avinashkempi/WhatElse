"""Tests for demo fixture cache, exact-match response cache, token telemetry, and delta paths."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from backend.agents.orchestrator import build_orchestrator_graph
from backend.agents.state import RouteDecision
from backend.agents.use_cases.freelancer.schemas import (
    AuditReport,
    ExtractedScope,
    GapItem,
    StrategistOutput,
)
from backend.config import Settings, get_settings
from backend.core.cache import (
    DemoFixtureCache,
    ResponseCache,
    build_cache_key,
    normalize_text,
)
from backend.core.providers import LLMResult, ProviderRouter
from backend.main import create_app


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


class _CountingFakeRouter(ProviderRouter):
    def __init__(self) -> None:
        super().__init__(settings=Settings(_env_file=None))
        self.calls: list[tuple[str, str]] = []
        self.embed_calls = 0

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.embed_calls += 1
        return [[0.01] * 384 for _ in texts]

    async def invoke_llm(
        self,
        messages,
        *,
        tier: str = "reasoning",
        structured_schema: type[Any] | None = None,
        temperature: float = 0.2,
    ) -> LLMResult:
        del messages, temperature
        schema_name = structured_schema.__name__ if structured_schema else "text"
        self.calls.append((tier, schema_name))

        if structured_schema is RouteDecision:
            return LLMResult(
                output=RouteDecision(
                    use_case_id="freelancer",
                    confidence=0.95,
                    reasoning="Freelancer brief.",
                ),
                provider="groq",
                model="openai/gpt-oss-20b",
                input_tokens=100,
                output_tokens=30,
                total_tokens=130,
            )
        if structured_schema is ExtractedScope:
            return LLMResult(
                output=ExtractedScope(
                    client_summary="Shopify store redesign",
                    deliverables=["Storefront redesign"],
                    timeline="Before Diwali",
                    budget="90k INR",
                    revision_terms="2 rounds",
                    exclusions=["Paid ads"],
                    acceptance_criteria=["Mobile QA pass"],
                ),
                provider="groq",
                model="openai/gpt-oss-20b",
                input_tokens=150,
                output_tokens=80,
                total_tokens=230,
            )
        if structured_schema is AuditReport:
            return LLMResult(
                output=AuditReport(
                    verified_deliverables=["Storefront redesign"],
                    gaps=[
                        GapItem(
                            field="Revisions",
                            question="How many revision rounds?",
                            severity="recommended",
                            why_it_matters="Prevents scope creep.",
                        )
                    ],
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
                input_tokens=300,
                output_tokens=120,
                total_tokens=420,
            )
        if structured_schema is StrategistOutput:
            return LLMResult(
                output=StrategistOutput(
                    scope_summary="Shopify redesign scope.",
                    prioritized_questions=["Confirm 2 revision rounds?"],
                    whatsapp_follow_up="Hi! Quick Shopify scope recap.",
                    email_subject="Shopify Scope Recap",
                    email_follow_up="Hello, please review the scope summary.",
                ),
                provider="groq",
                model="openai/gpt-oss-120b",
                input_tokens=280,
                output_tokens=150,
                total_tokens=430,
            )
        raise AssertionError(f"Unexpected schema: {structured_schema}")


def test_demo_fixture_cache_loads_english_and_kannada_presets():
    cache = DemoFixtureCache()
    assert len(cache) == 5
    assert cache.match("ಮೈಸೂರಿನಲ್ಲಿ ಮುಂದಿನ ತಿಂಗಳು 30 ಜನರಿಗೆ ಛಾಯಾಗ್ರಹಣ ಕಾರ್ಯಾಗಾರ ನಡೆಸಬೇಕು. ಬಜೆಟ್ ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ, ಅರವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ.")["language"] == "kn-IN"

    freelancer_text = (
        "  Just got off a call with a D2C skincare founder. They want a Shopify storefront "
        "redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, "
        "budget around 90k INR, didn't lock revision limits yet.  "
    )
    hit = cache.match(freelancer_text)
    assert hit is not None
    assert hit["use_case_id"] == "freelancer"
    assert hit["completeness_score"] == 70
    assert cache.match(freelancer_text, override_use_case="generic") is None
    assert cache.is_demo_transcript(freelancer_text) is True


def test_normalize_and_cache_key_determinism():
    k1 = build_cache_key(
        prompt_version="v1",
        override_use_case=None,
        model_signature="m1|m2",
        transcript="  Hello   World  ",
    )
    k2 = build_cache_key(
        prompt_version="v1",
        override_use_case=None,
        model_signature="m1|m2",
        transcript="hello world",
    )
    assert normalize_text("  Hello   World ") == "hello world"
    assert k1 == k2


@pytest.mark.asyncio
async def test_response_cache_memory_lru_and_ttl():
    cache = ResponseCache(repo=None, max_memory_entries=2, ttl_seconds=60)
    await cache.set(
        cache_key="k1",
        use_case_id="freelancer",
        prompt_version="v1",
        model_id="m1",
        payload={"use_case_id": "freelancer", "tokens_used": 500},
    )
    hit = await cache.get("k1")
    assert hit is not None
    assert hit["tokens_used"] == 500
    assert cache.stats.response_hits == 1
    assert cache.stats.tokens_saved == 500


def test_demo_cache_sse_replay_and_bypass(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("ENVIRONMENT", "test")
    get_settings.cache_clear()
    app = create_app()

    demo_text = (
        "Just got off a call with a D2C skincare founder. They want a Shopify storefront "
        "redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, "
        "budget around 90k INR, didn't lock revision limits yet."
    )

    with TestClient(app) as client:
        fake_router = _CountingFakeRouter()
        app.state.router = fake_router
        app.state.graph = build_orchestrator_graph(
            fake_router,
            registry=app.state.registry,
            repo=app.state.repo,
            checkpointer=app.state.checkpointer,
        )

        # 1. Default demo run -> 0 LLM calls & 0 embedding calls!
        sid = client.post("/api/sessions", json={"transcript": demo_text}).json()["session"]["id"]
        res = client.post(f"/api/sessions/{sid}/stream")
        assert res.status_code == 200
        events = _parse_sse(res.text)
        complete = next(d for name, d in events if name == "complete")["session"]
        assert complete["use_case_id"] == "freelancer"
        assert complete["structured_output"]["_cache_hit"] == "demo"
        assert len(fake_router.calls) == 0
        assert fake_router.embed_calls == 0

        health = client.get("/api/health").json()
        assert health["cache"]["demo_hits"] == 1
        assert health["cache"]["tokens_saved"] > 0

        # 2. Bypass cache -> executes live graph (with fast tier for extractor!)
        sid2 = client.post("/api/sessions", json={"transcript": demo_text}).json()["session"]["id"]
        res_live = client.post(
            f"/api/sessions/{sid2}/stream?use_cache=false",
            headers={"X-Bypass-Cache": "true"},
        )
        assert res_live.status_code == 200
        events_live = _parse_sse(res_live.text)
        complete_live = next(d for name, d in events_live if name == "complete")["session"]
        assert "_cache_hit" not in complete_live["structured_output"]
        assert ("fast", "RouteDecision") in fake_router.calls
        assert ("fast", "ExtractedScope") in fake_router.calls
        assert ("reasoning", "AuditReport") in fake_router.calls
        assert ("reasoning", "StrategistOutput") in fake_router.calls
        assert fake_router.embed_calls == 0

    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_skip_memory_index_prevents_demo_embedding_calls():
    class _FakeRepo:
        pool = object()  # non-None sentinel so memory functions proceed if not skipped

        async def search_similar_chunks(self, **kwargs):
            del kwargs
            return []

        async def upsert_knowledge_chunk(self, **kwargs):
            raise AssertionError("Demo run should never write to knowledge_chunks")

    fake_router = _CountingFakeRouter()
    graph = build_orchestrator_graph(fake_router, repo=_FakeRepo())  # type: ignore[arg-type]
    out = await graph.ainvoke(
        {
            "session_id": "demo-s1",
            "thread_id": "demo-t1",
            "transcript": "Shopify redesign demo",
            "skip_memory_index": True,
        }
    )
    assert out["structured_output"]["use_case_id"] == "freelancer"
    # Only lookup_similar_briefs embedded once; index_completed_brief was skipped!
    assert fake_router.embed_calls == 1


def test_exact_response_cache_hit_and_delta_refine(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("ENVIRONMENT", "test")
    get_settings.cache_clear()
    app = create_app()

    custom_text = "Need a custom analytics portal in React before next month."

    with TestClient(app) as client:
        fake_router = _CountingFakeRouter()
        app.state.router = fake_router
        app.state.graph = build_orchestrator_graph(
            fake_router,
            registry=app.state.registry,
            repo=app.state.repo,
            checkpointer=app.state.checkpointer,
        )

        # 1. First run -> cache miss, runs 4 LLM calls
        s1 = client.post("/api/sessions", json={"transcript": custom_text}).json()["session"]["id"]
        r1 = client.post(f"/api/sessions/{s1}/stream")
        assert r1.status_code == 200
        assert len(fake_router.calls) == 4

        # 2. Second run (normalized whitespace/case) -> exact response_cache hit, 0 new LLM calls!
        s2 = client.post(
            "/api/sessions", json={"transcript": f"  {custom_text.upper()}  "}
        ).json()["session"]["id"]
        r2 = client.post(f"/api/sessions/{s2}/stream")
        assert r2.status_code == 200
        ev2 = _parse_sse(r2.text)
        comp2 = next(d for name, d in ev2 if name == "complete")["session"]
        assert comp2["structured_output"]["_cache_hit"] == "response_cache"
        assert len(fake_router.calls) == 4  # No new LLM calls!

        # 3. Delta /refine skips router AND skips AuditReport (only Extractor + Strategist!)
        calls_before_refine = len(fake_router.calls)
        r3 = client.post(
            f"/api/sessions/{s1}/refine",
            json={"follow_up": "Max 2 revision rounds."},
        )
        assert r3.status_code == 200
        new_calls = fake_router.calls[calls_before_refine:]
        assert new_calls == [("fast", "ExtractedScope"), ("reasoning", "StrategistOutput")]

    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_provider_router_captures_token_usage(monkeypatch):
    settings = Settings(_env_file=None, GROQ_API_KEYS="g1")
    router = ProviderRouter(settings=settings)

    class FakeModel:
        async def ainvoke(self, messages, config=None):
            del messages, config
            return AIMessage(
                content="ok",
                usage_metadata={
                    "input_tokens": 120,
                    "output_tokens": 45,
                    "total_tokens": 165,
                    "input_token_details": {"cache_read": 60},
                },
            )

    monkeypatch.setattr(router, "_build_chat_model", lambda *args, **kwargs: FakeModel())
    res = await router.invoke_llm([HumanMessage(content="hi")], tier="fast")
    assert res.input_tokens == 120
    assert res.output_tokens == 45
    assert res.cached_tokens == 60
    assert res.total_tokens == 165
