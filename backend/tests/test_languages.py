"""Offline regression coverage for the multilingual conversation pipeline."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage

from backend.agents.state import compact_json
from backend.agents.use_cases.generic.schemas import GenericFacts, GenericGapOutput
from backend.agents.use_cases.real_estate.tools import _parse_indian_currency_inr
from backend.config import Settings, get_settings
from backend.core.providers import LLMResult, ProviderRouter
from backend.kannada import normalize_amounts
from backend.languages import (
    LANGUAGES,
    Preferences,
    canonical,
    detect,
    mismatched_prose,
)
from backend.main import create_app

SAMPLE = "ವೆಬ್‌ಸೈಟ್ ಬಜೆಟ್ ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ, ಅರವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ."


@pytest.mark.parametrize(
    ("text", "code"),
    [
        (SAMPLE, "kn-IN"),
        ("Nanage mane beku", "kn-IN"),
        ("ನನಗೆ website ಬೇಕು", "kn-IN"),
        ("ನನಗೆ 2BHK ಬೇಕು", "kn-IN"),
        ("मला घर पाहिजे", "mr-IN"),
        ("मुझे घर चाहिए", "hi-IN"),
        ("எனக்கு வீடு வேண்டும்", "ta-IN"),
        ("నాకు ఇల్లు కావాలి", "te-IN"),
        ("ഒരു വീട്", "ml-IN"),
        ("₹55,000", None),
    ],
)
def test_detect(text, code):
    assert detect(text) == code


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ಎರಡೂವರೆ ಲಕ್ಷ", 250000),
        ("ಒಂದೂವರೆ ಲಕ್ಷ", 150000),
        ("ಒಂದು ಕೋಟಿ", 10000000),
        ("ಎಂಭತ್ತು ಲಕ್ಷ", 8000000),
        ("೮೦ ಲಕ್ಷ", 8000000),
        ("1.35 ಕೋಟಿ", 13500000),
        ("50,000 ಅಲ್ಲ, 60,000 ರೂಪಾಯಿ.", 60000),
        (SAMPLE, 60000),
    ],
)
def test_amounts(text, expected):
    assert _parse_indian_currency_inr(text) == expected


def test_locales():
    assert len(LANGUAGES) == 23
    for code, (name, _) in LANGUAGES.items():
        assert canonical(name) == canonical(code) == code
    assert canonical("od-IN") == "or-IN"
    assert "60000" in normalize_amounts(SAMPLE)
    assert SAMPLE in compact_json([SAMPLE])
    assert (
        Preferences(requested_language="ta", detected_language="kn").resolve(SAMPLE)[
            "conversation_language"
        ]
        == "ta-IN"
    )


async def test_sarvam_chain():
    paths = []

    def respond(request):
        paths.append(request.url.path)
        if request.url.path == "/speech-to-text":
            assert b"saaras:v4" in request.content and b"unknown" in request.content
            return httpx.Response(
                200,
                json={
                    "transcript": SAMPLE,
                    "language_code": "kn-IN",
                    "language_probability": 0.97,
                },
            )
        body = json.loads(request.content)
        if request.url.path == "/translate":
            assert body["target_language_code"] == "kn-IN"
            return httpx.Response(200, json={"translated_text": "ವೆಬ್‌ಸೈಟ್ ಬೇಕು."})
        if request.url.path == "/text-to-speech":
            assert body["target_language_code"] == "kn-IN"
            return httpx.Response(200, json={"audios": ["YQ=="]})
        assert "60000" in body["messages"][-1]["content"]
        assert body["response_format"]["type"] == "json_schema"
        content = {
            "intent": "site",
            "detected_category": "business",
            "summary": "Need website.",
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(content)}}],
                "usage": {"total_tokens": 85},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        router = ProviderRouter(
            Settings(_env_file=None, SARVAM_API_KEYS="fake"), http_client=client
        )
        speech = await router.transcribe(b"test", language="auto")
        assert speech.confidence == 0.97
        message = HumanMessage(content=SAMPLE)
        result = await router.invoke_llm(
            [message],
            structured_schema=GenericFacts,
            language_context=Preferences().resolve(SAMPLE),
        )
        assert result.output.summary == "ವೆಬ್‌ಸೈಟ್ ಬೇಕು."
        assert message.content == SAMPLE
        assert result.total_tokens == 85
        assert (
            await router.synthesize("ನಮಸ್ಕಾರ", voice="kn-IN", provider="sarvam")
        ).audio_bytes == b"a"
        assert paths == [
            "/speech-to-text",
            "/v2/chat/completions",
            "/translate",
            "/text-to-speech",
        ]


def test_session_graph_and_cache(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    get_settings.cache_clear()
    app = create_app()
    calls = []

    async def invoke(messages, *, structured_schema, language_context, **kwargs):
        calls.append(language_context["output_language"])
        assert language_context["conversation_language"] == "kn-IN"
        if structured_schema is GenericFacts:
            result = GenericFacts(
                intent="site", detected_category="business", summary="Site"
            )
        else:
            assert structured_schema is GenericGapOutput
            result = GenericGapOutput(
                draft_action_message="Website", readiness_score=50
            )
        return LLMResult(result, "mock", "local")

    with TestClient(app) as client:
        monkeypatch.setattr(app.state.router, "invoke_llm", invoke)
        assert len(client.get("/api/languages").json()) == 23
        assert (
            client.post(
                "/api/sessions", json={"transcript": "x", "output_language": "invalid"}
            ).status_code
            == 422
        )
        for lang in ("en-IN", "en-IN", "kn-IN"):
            rec = client.post(
                "/api/sessions", json={"transcript": SAMPLE, "output_language": lang}
            ).json()["session"]
            assert rec["language_context"]["conversation_language"] == "kn-IN"
            path = "/api/sessions/" + rec["id"]
            response = client.post(path + "/stream?override_use_case=generic")
            assert "event: complete" in response.text
            assert (
                client.get(path).json()["session"]["language_context"][
                    "output_language"
                ]
                == lang
            )
        assert calls == ["en-IN", "en-IN", "kn-IN", "kn-IN"]
        assert len(client.get("/api/sessions").json()["sessions"]) == 3
    get_settings.cache_clear()


@pytest.mark.parametrize("code", LANGUAGES)
def test_native_scripts(code):
    context = Preferences(requested_language=code).resolve("demo")
    native = LANGUAGES[code][1]
    assert not list(mismatched_prose({"question": native, "summary": native}, context))
    if code != "en-IN":
        assert list(mismatched_prose({"question": "What is the budget?"}, context))
