"""Workspace locale stays stable across intake, answer cards and draft languages."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.agents.use_cases.real_estate import construction
from backend.agents.use_cases.real_estate.schemas import (
    ConstructionFact,
    ConstructionUpdate,
)
from backend.config import Settings, get_settings
from backend.core.providers import LLMResult, ProviderRouter, TranscriptResult
from backend.main import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        yield client
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("lang", "note", "answer", "intro"),
    [
        ("kn-IN", "ಮನೆ ಕಟ್ಟಿಸಬೇಕು. ಬಜೆಟ್ ನಲವತ್ತು ಲಕ್ಷ.", "ಪ್ರತಿ ಹಂತದ ನಂತರ", "ನಮಸ್ಕಾರ"),
        ("en-IN", "Build a house. Budget 40 lakh.", "After every stage", "Hello"),
        ("hi-IN", "घर बनवाना है। बजट चालीस लाख।", "हर चरण के बाद", "नमस्ते"),
    ],
)
def test_language_lock(client, monkeypatch, lang, note, answer, intro):
    router = client.app.state.router

    async def speech(audio_bytes, **kwargs):
        assert kwargs["language"] == lang
        return TranscriptResult("UPI", "ta-IN", "mock", "test")

    async def invoke(messages, **kwargs):
        data = json.loads(messages[-1].content)
        if "answered_fields" in data:
            assert "budget" not in data["current"]
            assert data["answered_fields"] == ["payment"]
            changes = [
                ("payment", "After each stage", "ಪ್ರತಿ ಹಂತದ ನಂತರ"),
                ("budget", "INR 9000000", "₹9000000"),
            ]
        else:
            changes = [
                ("property", "House", "ಮನೆ"),
                ("budget", "INR 4000000", "₹4000000"),
            ]
        return LLMResult(
            ConstructionUpdate(
                changes=[
                    ConstructionFact(key=k, value=en, kannada=kn, status="confirmed")
                    for k, en, kn in changes
                ]
            ),
            "mock",
            "test",
        )

    async def translate(text, source, target):
        if target == "hi-IN":
            return "घर। हर चरण के बाद भुगतान।" if "stage" in text else "घर।"
        assert source == lang
        raise RuntimeError("Native fallback")

    monkeypatch.setattr(router, "transcribe", speech)
    monkeypatch.setattr(router, "invoke_llm", invoke)
    monkeypatch.setattr(router, "translate", translate)
    voice = client.post(
        "/api/transcribe",
        files={"file": ("speech.wav", b"test")},
        data={"language": lang},
    ).json()
    assert voice["language"] == lang
    record = client.post(
        "/api/sessions",
        json={
            "transcript": note,
            "compact": True,
            "requested_language": lang,
            "detected_language": "ta-IN",
        },
    ).json()["session"]
    path = "/api/sessions/" + record["id"]
    assert record["language_context"]["compact"]
    assert "event: complete" in client.post(path + "/stream").text
    for version, value in enumerate([answer, voice["text"]], 2):
        res = client.post(
            path + "/refine", json={"answers": [{"field": "payment", "answer": value}]}
        )
        assert "event: complete" in res.text
        saved = client.get(path).json()["session"]
        out = saved["structured_output"]
        assert saved["language_context"]["conversation_language"] == lang
        assert out["_follow_up_languages"] == [lang] * (version - 1)
        assert out["construction"]["budget"] == 4000000
        assert (
            out["gaps"][0]["question"]
            == construction.FIELDS["location"][
                {"en-IN": 1, "kn-IN": 2, "hi-IN": 3}[lang]
            ]
        )
        assert "payment" not in {g["field"] for g in out["gaps"]}
    for target in ("hi-IN", "kn-IN", "en-IN", lang):
        rec = client.post(
            path + "/presentation",
            json={"language": target, "format": "whatsapp", "version": 3},
        ).json()["session"]
        assert rec["language_context"]["conversation_language"] == lang
        draft = rec["structured_output"]["whatsapp_follow_up"]
        assert "₹40,00,000" in draft
    assert draft.startswith(intro)
    edited = client.patch(path, json={"transcript": "₹40,00,000"}).json()["session"]
    assert edited["language_context"]["conversation_language"] == lang


def test_auto_locale_retained_on_edit(client):
    session = client.post("/api/sessions", json={"transcript": "ಮನೆ ಕಟ್ಟಿಸಬೇಕು"}).json()[
        "session"
    ]
    edited = client.patch(
        "/api/sessions/" + session["id"], json={"transcript": "Mysuru 1200 sqft"}
    ).json()["session"]
    assert edited["language_context"]["conversation_language"] == "kn-IN"


async def test_retry_unexpected_script(monkeypatch):
    router = ProviderRouter(
        Settings(_env_file=None, SARVAM_API_KEYS="fake", GROQ_API_KEYS="fake")
    )

    async def wrong(*args):
        return TranscriptResult("हर चरण के बाद", "kn-IN", "sarvam", "fake")

    async def right(*args):
        assert args[-1] == "kn-IN"
        return TranscriptResult("ಪ್ರತಿ ಹಂತದ ನಂತರ", "kn-IN", "groq", "fake")

    monkeypatch.setattr(router, "_transcribe_sarvam", wrong)
    monkeypatch.setattr(router, "_transcribe_groq", right)
    assert (await router.transcribe(b"test", language="kn-IN")).provider == "groq"


def test_hindi_cost_labels():
    assert "4000000" in construction.normalize("बजट चालीस लाख रुपये")
    assert "2500000" in construction.normalize("२५ लाख")
    assert "बची राशि ₹5,00,000" in construction.with_costs(
        "", {"difference": 500000}, "hi-IN"
    )
    assert "बजट से अधिक खर्च ₹2,00,000" in construction.with_costs(
        "", {"difference": -200000}, "hi-IN"
    )


def test_hindi_explicit_amounts_survive_partial_extraction():
    note = "मुझे मैसूर में 2 कमरों का घर बनवाना है। बजट 40 लाख रुपये है। सामग्री का खर्च 25 लाख रुपये और मजदूरी 10 लाख रुपये है।"
    changed = {}
    construction.reconcile(changed, construction.normalize(note), 1)
    money = construction.metrics({key: fact["value"] for key, fact in changed.items()})
    assert money["construction"] == {
        "budget": 4000000,
        "materials": 2500000,
        "labour": 1000000,
        "subtotal": 3500000,
        "difference": 500000,
    }


@pytest.mark.parametrize("count", [1, 3])
def test_single_construction_review(client, monkeypatch, count):
    """Card labels must not prevent recovery of omitted Kannada answers."""
    router = client.app.state.router
    calls = []

    async def invoke(messages, **kwargs):
        calls.append(json.loads(messages[-1].content))
        # An unrelated model change must not overwrite the confirmed budget.
        return LLMResult(
            ConstructionUpdate(
                changes=[
                    ConstructionFact(
                        key="budget",
                        value="INR 9000000",
                        kannada="₹9000000",
                        status="confirmed",
                    )
                ]
            ),
            "mock",
            "test",
        )

    async def translate(*args):
        raise RuntimeError("Native fallback")

    monkeypatch.setattr(router, "invoke_llm", invoke)
    monkeypatch.setattr(router, "translate", translate)
    note = "ಮನೆ ಕಟ್ಟಿಸಬೇಕು. ಬಜೆಟ್ ನಲವತ್ತು ಲಕ್ಷ."
    rec = client.post(
        "/api/sessions", json={"transcript": note, "compact": True}
    ).json()["session"]
    path = "/api/sessions/" + rec["id"]
    assert "event: complete" in client.post(path + "/stream").text
    answers = [
        {"field": "legal", "answer": "ನಕ್ಷೆ ಮತ್ತು ಅನುಮತಿಗಳನ್ನು ನಾನೇ ಪಡೆಯುತ್ತೇನೆ."},
        {"field": "exclusions", "answer": "ಒಳಾಂಗಣ ಕೆಲಸ ಸೇರಿಲ್ಲ."},
        {"field": "payment", "answer": "ಪ್ರತಿ ಹಂತ ಮುಗಿದ ನಂತರ ಪಾವತಿ ಮಾಡುತ್ತೇನೆ."},
    ][:count]
    stream = client.post(path + "/refine", json={"answers": answers}).text
    assert "event: complete" in stream and "event: interrupt" not in stream
    assert len(calls) == 2
    saved = client.get(path).json()["session"]
    output = saved["structured_output"]
    assert saved["status"] == "completed"
    assert saved["completeness_score"] == (1 + count) * 10
    assert output["construction"]["budget"] == 4000000
    assert set(output["_brief"]["history"][-1]) == {a["field"] for a in answers}
    assert saved["missing_gaps"] == output["prioritized_questions"] == []
    assert len(output["gaps"]) == 9 - count
    draft = client.post(
        path + "/presentation",
        json={"version": 2, "language": "en-IN", "format": "whatsapp"},
    ).json()["session"]["structured_output"]["whatsapp_follow_up"]
    assert "permissions" in draft and "?" not in draft


@pytest.mark.parametrize("skip", [False, True])
def test_empty_construction_extraction_only_asks_once(client, monkeypatch, skip):
    async def invoke(*args, **kwargs):
        return LLMResult(ConstructionUpdate(changes=[]), "mock", "test")

    monkeypatch.setattr(client.app.state.router, "invoke_llm", invoke)
    rec = client.post(
        "/api/sessions", json={"transcript": "House construction."}
    ).json()["session"]
    path = "/api/sessions/" + rec["id"]
    assert "event: complete" in client.post(path + "/stream").text
    initial = client.get(path).json()["session"]
    assert len(initial["missing_gaps"]) == 10
    if skip:
        result = client.post(path + "/resume", json={"answer": "skip"})
    else:
        result = client.post(
            path + "/refine", json={"follow_up": "Nothing confirmed yet."}
        )
    assert "event: complete" in result.text
    saved = client.get(path).json()["session"]
    assert saved["completeness_score"] == 0 and saved["missing_gaps"] == []
    assert saved["structured_output"]["_brief"]["facts"] == {}
