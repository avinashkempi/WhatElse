"""End-to-end quick brief tests with deterministic provider responses."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.agents.brief import BriefUpdate, Change
from backend.agents.state import prune_resolved_gaps
from backend.agents.use_cases.freelancer.schemas import ExtractedScope
from backend.agents.use_cases.freelancer.tools import score_scope_completeness
from backend.agents.use_cases.real_estate.tools import _parse_indian_currency_inr
from backend.config import get_settings
from backend.core.providers import LLMResult
from backend.kannada import normalize_amounts
from backend.languages import Preferences, detect, mismatched_prose
from backend.main import create_app

NOTE = "ಬಟ್ಟೆ ಮಾರಾಟ ಮಾಡಲು ವೆಬ್‌ಸೈಟ್ ಬೇಕು. ಬಜೆಟ್ ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ. ಮೂರು ವಾರಗಳಲ್ಲಿ ಕೆಲಸ ಮುಗಿಸಬೇಕು."
UPDATE = "ಬಜೆಟ್ ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ, ಎಪ್ಪತ್ತೈದು ಸಾವಿರ ರೂಪಾಯಿ. ನಾಲ್ಕು ವಾರಗಳ ಸಮಯ ಇದೆ. Razorpay ಬಳಸಿ."


def test_regressions():
    assert _parse_indian_currency_inr("ಒಂದು ಲಕ್ಷ ಐವತ್ತು ಸಾವಿರ") == 150000
    assert _parse_indian_currency_inr("ಒಂದು ಕೋಟಿ ಇಪ್ಪತ್ತೈದು ಲಕ್ಷ ಅರವತ್ತು ಸಾವಿರ") == 12560000
    assert "75000" in normalize_amounts(UPDATE)
    assert "50000" not in normalize_amounts(UPDATE)
    assert detect("Naale website mugisi") == "kn-IN"
    assert list(
        mismatched_prose(
            {"question": "ನಮಸ್ಕಾರ What is your budget and timeline?"},
            Preferences().resolve(NOTE),
        )
    )
    score, missing = score_scope_completeness(
        ExtractedScope(
            client_summary="Website",
            deliverables=["Website"],
            budget="Not decided yet",
            revision_terms="Unlimited",
            timeline="ಆದಷ್ಟು ಬೇಗ",
            acceptance_criteria=["testing"],
        )
    )
    assert score == 40
    gaps = [{"field": "ಬಜೆಟ್"}]
    assert (
        prune_resolved_gaps(
            gaps,
            completeness_score=score,
            missing_pillars=missing,
            follow_up_answers=["ಬಜೆಟ್: ಇನ್ನೂ ನಿರ್ಧರಿಸಿಲ್ಲ"],
        )
        == gaps
    )


@pytest.fixture
def workspace(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    get_settings.cache_clear()
    app = create_app()
    calls, translations = [], []

    async def translate(text, source, target):
        translations.append((text, source, target))
        if source == "kn-IN":
            if "75000" in text:
                return "Budget 75000 INR. 4 weeks. Use Razorpay."
            if "50000" in text:
                return "Build a clothing website. Budget 50000 INR. 3 weeks."
            return "Budget not decided"
        return "ಗ್ರಾಹಕರಿಗೆ ವೆಬ್‌ಸೈಟ್ ಬೇಕು. ಯೋಜನೆಯ ಮುಖ್ಯ ವಿವರಗಳು ಹೀಗಿವೆ. " + text

    async def invoke(messages, **kwargs):
        data = json.loads(messages[-1].content)
        calls.append(data)
        if "Razorpay" in data["note"]:
            changes = [
                Change(key="payment", value="Razorpay", status="confirmed"),
                Change(key="budget", value="INR 50000", status="confirmed"),
            ]
        elif "not decided" in data["note"]:
            changes = []
        else:
            changes = [
                Change(
                    key="deliverables",
                    value="Build a clothing website",
                    status="confirmed",
                )
            ]
        return LLMResult(
            BriefUpdate(use_case_id="freelancer", changes=changes),
            "mock",
            "local",
            total_tokens=20,
        )

    with TestClient(app) as client:
        monkeypatch.setattr(app.state.router, "invoke_llm", invoke)
        monkeypatch.setattr(app.state.router, "translate", translate)
        yield client, calls, translations
    get_settings.cache_clear()


def create(client):
    session = client.post(
        "/api/sessions", json={"transcript": NOTE, "compact": True}
    ).json()["session"]
    return "/api/sessions/" + session["id"]


def test_quick_brief_lifecycle(workspace):
    client, calls, translations = workspace
    path = create(client)
    stream = client.post(path + "/stream")
    assert "event: preview" in stream.text and "event: complete" in stream.text
    rec = client.get(path).json()["session"]
    assert rec["transcript"] == NOTE
    assert "50,000" in rec["structured_output"]["summary"]
    assert len(calls) == 1 and len(translations) == 2
    assert "email_follow_up" not in rec["structured_output"]
    assert (
        "event: complete"
        in client.post(path + "/refine", json={"follow_up": UPDATE}).text
    )
    assert len(calls) == 2 and len(translations) == 4
    assert (
        "clothing" not in calls[1]["note"]
        and "clothing" in calls[1]["current"]["deliverables"]
    )
    rec = client.get(path).json()["session"]
    out = rec["structured_output"]
    assert "75,000" in out["summary"] and "50,000" not in out["summary"]
    assert "4 weeks" in out["timeline"] and out["summary"].count("Razorpay") == 1
    assert "payment" in {g["field"] for g in out["gaps"]}
    assert out["_follow_ups"] == [UPDATE]
    assert out["_brief"]["version"] == 2
    for lang in ["en-IN", "kn-IN"]:
        res = client.post(
            path + "/presentation",
            json={"language": lang, "version": 2, "format": "email"},
        )
        assert res.status_code == 200
        updated = res.json()["session"]
        assert updated["language_context"]["conversation_language"] == "kn-IN"
        assert "75,000" in updated["structured_output"]["email_follow_up"]
    assert len(calls) == 2 and len(translations) == 4
    assert (
        client.post(
            path + "/presentation", json={"version": 1, "language": "kn-IN"}
        ).status_code
        == 409
    )
    client.post(
        path + "/refine",
        json={"answers": [{"field": "budget", "answer": "ಇನ್ನೂ ನಿರ್ಧರಿಸಿಲ್ಲ"}]},
    )
    out = client.get(path).json()["session"]["structured_output"]
    assert "budget" in {g["field"] for g in out["gaps"]}
    assert "75,000" not in out["summary"]
    assert "email_follow_up" not in out
    edited = client.patch(path, json={"transcript": "ಒಂದು ವೆಬ್‌ಸೈಟ್ ಬೇಕು"}).json()["session"]
    assert edited["status"] == "active" and "summary" not in edited["structured_output"]
    assert len(edited["structured_output"]["_follow_ups"]) == 2


def test_quick_cache_isolation_and_concurrency(workspace):
    client, calls, translations = workspace
    path = create(client)
    client.app.state.active_sessions.add(path.split("/")[-1])
    assert client.post(path + "/stream").status_code == 409
    client.app.state.active_sessions.clear()
    assert "event: complete" in client.post(path + "/stream").text
    second = create(client)
    assert "response_cache" in client.post(second + "/stream").text
    assert len(calls) == 1 and len(translations) == 2
    assert (
        client.post(
            path + "/presentation",
            headers={"x-workspace-key": "f" * 64},
            json={"language": "kn-IN", "version": 1},
        ).status_code
        == 404
    )
