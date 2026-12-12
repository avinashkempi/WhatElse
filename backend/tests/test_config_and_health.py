"""Tests for application configuration, database URL parsing, and health endpoint."""

from fastapi.testclient import TestClient

from backend.config import Settings, parse_csv_keys
from backend.main import create_app


def test_parse_csv_keys():
    assert parse_csv_keys(" k1 , , k2,k3 ") == ["k1", "k2", "k3"]
    assert parse_csv_keys("") == []


def test_settings_multi_key_and_direct_url():
    settings = Settings(
        _env_file=None,
        GROQ_API_KEYS="g1, g2, g3",
        GEMINI_API_KEYS="gem1,gem2",
        DATABASE_URL="postgresql://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require",
    )
    assert settings.groq_api_keys == ["g1", "g2", "g3"]
    assert settings.gemini_api_keys == ["gem1", "gem2"]
    assert (
        settings.effective_direct_database_url
        == "postgresql://user:pass@ep-cool.us-east-2.aws.neon.tech/neondb?sslmode=require"
    )
    assert settings.provider_key_counts()["groq"] == 3


def test_health_endpoint_without_db(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    from backend.config import get_settings

    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["app"] == "WhatElse"
    assert body["status"] == "degraded"
    assert body["database"]["connected"] is False
    get_settings.cache_clear()
