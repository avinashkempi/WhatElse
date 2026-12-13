"""Approval protocol, including owner isolation and immutable receipts."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.config import get_settings
from backend.main import create_app


@pytest.fixture()
def workspace(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("OBSERVABILITY_PROVIDER", "none")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        client.headers["X-Workspace-Key"] = "a" * 64
        session = client.post(
            "/api/sessions", json={"transcript": "Private note"}
        ).json()["session"]
        assert "owner_hash" not in session
        yield client, "/api/sessions/" + session["id"]
    get_settings.cache_clear()


def action(client, path, action="request", version=0, state="draft", **fields):
    return client.post(
        path + "/reviews",
        json={
            "format": "scope",
            "version": version,
            "state": state,
            "action": action,
            **fields,
        },
    )


def test_review_round_trip(workspace):
    client, path = workspace
    draft = action(client, path, "save", body="Two rounds").json()[0]
    assert draft["state"] == "draft" and not draft["token"]
    first = action(client, path, version=1, body="Two rounds").json()[0]
    assert first["version"] == 1
    assert action(client, path, "finalize", 1, "pending").status_code == 409
    assert action(client, path, "save", 1, "pending", body="Replace").status_code == 409
    token = first["token"]
    guest = client.post("/api/review", json={"token": token})
    assert "Private note" not in guest.text and "token" not in guest.text
    assert guest.json()["body"] == "Two rounds"
    change = {"token": token, "decision": "changes"}
    assert (
        client.post("/api/review", json={**change, "feedback": " "}).status_code == 422
    )
    assert client.post(
        "/api/review", json={**change, "feedback": "Three please"}
    ).is_success
    second = action(client, path, "request", 1, "changes", body="Three rounds").json()[
        1
    ]
    assert second["version"] == 2 and token != second["token"]
    assert (
        client.post(
            "/api/review", json={"token": token, "decision": "approved"}
        ).status_code
        == 409
    )
    approve = {"token": second["token"], "decision": "approved"}
    assert client.post("/api/review", json=approve).json()["decided_at"]
    assert client.post("/api/review", json=approve).status_code == 409
    assert action(client, path, "revoke", 2, "pending").status_code == 409
    final = action(client, path, "finalize", 2, "approved").json()[1]
    assert final["finalized_at"] and final["body"] == "Three rounds"
    assert (
        client.post("/api/review", json={"token": second["token"]}).json()["state"]
        == "finalized"
    )
    action(client, path, format="email", body="Separate message")
    assert client.get("/api/sessions").json()["sessions"][0]["review_states"] == {
        "scope": "finalized",
        "email": "pending",
    }
    client.patch(path, json={"structured_output": {"summary": "Different"}})
    action(client, path, "save", 2, "finalized", body="New draft")
    scope = [r for r in client.get(path + "/reviews").json() if r["format"] == "scope"]
    assert scope[0]["feedback"] == "Three please"
    assert scope[1] == final and scope[2]["state"] == "draft"


def test_review_isolation_and_revocation(workspace):
    client, path = workspace
    token = action(client, path, body="Public text").json()[0]["token"]
    client.headers["X-Workspace-Key"] = "b" * 64
    assert not client.get("/api/sessions").json()["sessions"]
    assert client.get(path).status_code == 404
    assert client.get(path + "/reviews").status_code == 404
    assert client.post(path + "/stream").status_code == 404
    assert client.patch(path, json={"transcript": "Changed"}).status_code == 404
    assert client.delete(path).status_code == 404
    assert action(client, path, "revoke", 1, "pending").status_code == 404
    assert client.post("/api/review", json={"token": token}).is_success
    assert (
        client.post(
            "/api/review", json={"token": token, "decision": "finalized"}
        ).status_code
        == 422
    )
    client.headers["X-Workspace-Key"] = "a" * 64
    assert action(client, path, "revoke", 1, "pending").is_success
    assert client.post("/api/review", json={"token": token}).status_code == 404
    new = action(client, path, "request", 1, "revoked", body="Public text").json()[1]
    assert token != new["token"]
    client.delete(path)
    assert client.post("/api/review", json={"token": new["token"]}).status_code == 404


def test_expired_review(workspace):
    client, path = workspace
    token = action(client, path, body="Public text").json()[0]["token"]
    row = client.app.state.reviews[path.split("/")[-1]][0]
    row.expires_at = datetime.now(UTC) - timedelta(hours=1)
    assert (
        client.post(
            "/api/review", json={"token": token, "decision": "approved"}
        ).status_code
        == 404
    )
    assert client.get(path + "/reviews").json()[0]["state"] == "expired"
    assert (
        action(client, path, "request", 1, "expired", body="New").json()[1]["token"]
        != token
    )
