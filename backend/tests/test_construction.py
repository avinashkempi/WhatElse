"""Contractor routing, monetary evidence and Kannada client approval."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.agents.use_cases.real_estate import construction as c
from backend.agents.use_cases.real_estate.schemas import (
    ConstructionFact,
    ConstructionUpdate,
)
from backend.config import get_settings
from backend.core.providers import LLMResult
from backend.main import create_app

SAMPLE = json.loads(
    (Path(c.__file__).parents[2] / "demo_cache/construction_kn.json").read_text()
)
FOLLOW = "ಬಜೆಟ್ ನಲವತ್ತು ಲಕ್ಷ ಅಲ್ಲ, ನಲವತ್ತೈದು ಲಕ್ಷ ರೂಪಾಯಿ. ನಕ್ಷೆ ಮತ್ತು ಅನುಮತಿಗಳನ್ನು ನಾನು ಪಡೆಯುತ್ತೇನೆ. ಒಳಾಂಗಣ ಕೆಲಸ ಸೇರಿಲ್ಲ. ಪ್ರತಿ ಹಂತ ಮುಗಿದ ಮೇಲೆ ಪಾವತಿ ಮಾಡುತ್ತೇನೆ."


@pytest.mark.parametrize(
    "note",
    [
        "The client wants to build a house. Budget 40 lakh.",
        "Construct a 3 BHK villa for my client",
        "ಮನೆ ನಿರ್ಮಾಣಕ್ಕೆ ಬಜೆಟ್ ೪೦ ಲಕ್ಷ",
        "Mysuru alli mane kattisbeku",
        SAMPLE["transcript"],
    ],
)
def test_contractor(note):
    assert c.matches(note)


def test_no_construction():
    assert not c.matches("Build a home page for a client")
    assert not c.matches("Build a website for a house construction company")
    assert not c.matches("Visited an apartment under construction, asking 85 lakh")
    assert not c.matches("ಮನೆ ಖರೀದಿಸಬೇಕು. ಬೆಲೆ ಎಷ್ಟು?")


def test_costs():
    assert c.normalize("ಒಂದು ಸಾವಿರದ ಎರಡು ನೂರು ಚದರ ಅಡಿ") == "1200 ಚದರ ಅಡಿ"
    assert c.normalize("1.25 Cr, 40 lakh, ೪೦ ಲಕ್ಷ") == "12500000, 4000000, 4000000"
    assert not c.amount("INR 2000 per sq ft")
    assert not c.amount("INR 2000000-2500000")
    assert not c.amount("INR 4000000 including labour")
    money = c.metrics({"budget": "1000000", "materials": "900000", "labour": "200000"})[
        "construction"
    ]
    assert money["difference"] == -100000
    assert "ಬಜೆಟ್ ಮೀರಿದ ಮೊತ್ತ ₹1,00,000" in c.summaries({}, money)["kn-IN"]
    assert "subtotal" not in c.metrics({"materials": "1000000"})["construction"]


@pytest.mark.parametrize("cached", [False, True])
def test_house_to_review(monkeypatch, cached):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    monkeypatch.setenv("ENABLE_DEMO_CACHE", "true")
    get_settings.cache_clear()
    app = create_app()
    calls = []

    async def translate(*args):
        raise RuntimeError("Unavailable")

    async def extract(messages, **options):
        assert options["structured_schema"] is ConstructionUpdate
        data = json.loads(messages[-1].content)
        calls.append(data)
        # Omit sensitive clauses and supply wrong amounts to exercise reconciliation.
        items = [("budget", "INR 9000000", "₹9000000")]
        if not data["current"]:
            items.extend(
                [
                    ("location", "Mysuru", "ಮೈಸೂರು"),
                    ("timeline", "8 months", "8 ತಿಂಗಳು"),
                    ("area", "1200 sqft", "1200 ಚದರ ಅಡಿ"),
                ]
            )
        return LLMResult(
            ConstructionUpdate(
                changes=[
                    ConstructionFact(key=k, value=v, kannada=kn, status="confirmed")
                    for k, v, kn in items
                ]
                + [
                    ConstructionFact(
                        key="costs", value="", kannada="", status="unconfirmed"
                    ),
                    ConstructionFact(
                        key="area",
                        value="Area not specified.",
                        kannada="",
                        status="unconfirmed",
                    ),
                ]
            ),
            "mock",
            "local",
        )

    with TestClient(app) as client:
        monkeypatch.setattr(app.state.router, "invoke_llm", extract)
        monkeypatch.setattr(app.state.router, "translate", translate)
        client.headers["X-Workspace-Key"] = "b" * 64
        session = client.post(
            "/api/sessions",
            json={"transcript": SAMPLE["transcript"], "compact": cached},
        ).json()["session"]
        path = "/api/sessions/" + session["id"]
        assert (
            "event: complete"
            in client.post(path + "/stream", params={"use_cache": cached}).text
        )
        assert len(calls) == int(not cached)
        rec = client.get(path).json()["session"]
        assert rec["use_case_id"] == "real_estate"
        assert rec["completeness_score"] == 70
        assert {g["field"] for g in rec["missing_gaps"]} == {
            "payment",
            "legal",
            "exclusions",
        }
        assert rec["structured_output"]["construction"]["difference"] == 500000
        assert (
            "event: complete"
            in client.post(path + "/refine", json={"follow_up": FOLLOW}).text
        )
        rec = client.get(path).json()["session"]
        assert rec["use_case_id"] == "real_estate" and rec["completeness_score"] == 100
        assert rec["structured_output"]["gaps"] == rec["missing_gaps"] == []
        for lang, term in [
            ("en-IN", "Interior work is excluded"),
            ("kn-IN", "ಒಳಾಂಗಣ ಕೆಲಸ ಸೇರಿಲ್ಲ"),
        ]:
            result = client.post(
                path + "/presentation",
                json={"language": lang, "version": 2, "format": "whatsapp"},
            )
            body = result.json()["session"]["structured_output"]["whatsapp_follow_up"]
            assert term in body and "45,00,000" in body and "40,00,000" not in body
        payload = {
            "format": "whatsapp",
            "version": 0,
            "state": "draft",
            "action": "request",
            "body": body,
        }
        token = client.post(path + "/reviews", json=payload).json()[0]["token"]
        assert client.post(
            "/api/review", json={"token": token, "decision": "approved"}
        ).is_success
        final = client.post(
            path + "/reviews",
            json={**payload, "version": 1, "state": "approved", "action": "finalize"},
        )
        assert final.json()[0]["state"] == "finalized"
        rates = (
            "ಸಿಮೆಂಟ್ ಚೀಲಕ್ಕೆ 400 ರೂಪಾಯಿ. ಉಕ್ಕಿನ ದರ ಪ್ರತಿ ಕಿಲೋಗೆ 65 ರೂಪಾಯಿ. ಇವೆರಡೂ ಸಾಮಗ್ರಿಗಳ ಒಟ್ಟು ವೆಚ್ಚದಲ್ಲಿ ಸೇರಿವೆ."
        )
        before = len(calls)
        assert (
            "event: complete"
            in client.post(path + "/refine", json={"follow_up": rates}).text
        )
        out = client.get(path).json()["session"]["structured_output"]
        assert rates in out["summary"] and len(calls) == before
        assert out["construction"]["subtotal"] == 3500000
        assert "INR 65 per kg" in out["_brief"]["summaries"]["en-IN"]
        assert "whatsapp_follow_up" not in out
        assert client.get(path + "/reviews").json()[0]["body"] == body
    get_settings.cache_clear()
