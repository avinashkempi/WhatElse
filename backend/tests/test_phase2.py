"""Phase 2 tests for KeyPool rotation, ProviderRouter fallbacks, and speech endpoints."""

import base64

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from backend.config import Settings, get_settings
from backend.core.key_pool import KeyPool, KeyPoolRegistry, ProviderExhaustedError
from backend.core.providers import (
    ProviderRouter,
    TranscriptResult,
    TTSResult,
    parse_default_tts_chain,
    resolve_edge_voice,
)
from backend.main import create_app


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


class _FakeHTTPStatusError(httpx.HTTPStatusError):
    def __init__(self, status_code: int, message: str = "error") -> None:
        req = httpx.Request("POST", "https://example.test")
        resp = httpx.Response(status_code=status_code, request=req)
        super().__init__(message, request=req, response=resp)


@pytest.mark.asyncio
async def test_key_pool_round_robin_cooldown_and_recovery():
    clock = FakeClock()
    pool = KeyPool("groq", ["k1", "k2", "k3"], clock=clock)

    assert await pool.acquire() == "k1"
    assert await pool.acquire() == "k2"
    assert await pool.acquire() == "k3"
    assert await pool.acquire() == "k1"

    await pool.mark_rate_limited("k2", retry_after=30.0)
    status = pool.status()
    assert status == {"total": 3, "active": 2, "cooling_down": 1, "exhausted": 0}

    acquired = [await pool.acquire(), await pool.acquire()]
    assert "k2" not in acquired

    clock.now += 31.0
    assert pool.status()["active"] == 3


@pytest.mark.asyncio
async def test_key_pool_exhaustion():
    pool = KeyPool("groq", ["k1", "k2"])
    await pool.mark_exhausted("k1", "401 invalid")
    assert await pool.acquire() == "k2"
    await pool.mark_exhausted("k2", "402 quota")
    with pytest.raises(ProviderExhaustedError):
        await pool.acquire()


def test_tts_chain_and_voice_resolution():
    assert parse_default_tts_chain(
        "Bulbul as default; edge-tts as fallback if it expires"
    ) == ["sarvam", "edge-tts"]
    assert parse_default_tts_chain("edge-tts", override="elevenlabs") == [
        "elevenlabs",
        "edge-tts",
    ]
    assert resolve_edge_voice("hi-IN") == "hi-IN-SwaraNeural"
    assert resolve_edge_voice("kn-IN-SapnaNeural") == "kn-IN-SapnaNeural"


@pytest.mark.asyncio
async def test_llm_rotates_keys_and_falls_back_to_gemini(monkeypatch):
    settings = Settings(
        _env_file=None,
        GROQ_API_KEYS="g1,g2",
        GEMINI_API_KEYS="gem1",
    )
    router = ProviderRouter(settings=settings)
    calls: list[tuple[str, str, str]] = []

    class FakeRunnable:
        def __init__(self, provider: str, model: str, api_key: str) -> None:
            self.provider = provider
            self.model = model
            self.api_key = api_key

        async def ainvoke(self, messages, config=None):
            calls.append((self.provider, self.model, self.api_key))
            if self.provider == "groq":
                raise _FakeHTTPStatusError(429, "rate limit exceeded")
            return AIMessage(content="ok from gemini")

    monkeypatch.setattr(
        router,
        "_build_chat_model",
        lambda prov, mod, key, temp: FakeRunnable(prov, mod, key),
    )

    result = await router.invoke_llm([HumanMessage(content="hi")], tier="fast")
    assert result.provider == "gemini"
    assert result.model == "gemini-flash-latest"
    assert result.output.content == "ok from gemini"
    assert ("groq", "openai/gpt-oss-20b", "g1") in calls
    assert ("groq", "openai/gpt-oss-20b", "g2") in calls


@pytest.mark.asyncio
async def test_stt_falls_back_from_groq_to_sarvam(monkeypatch):
    settings = Settings(
        _env_file=None,
        GROQ_API_KEYS="g1",
        SARVAM_API_KEYS="s1",
    )
    router = ProviderRouter(settings=settings)

    async def fail_groq(*args, **kwargs):
        raise _FakeHTTPStatusError(429, "groq busy")

    async def ok_sarvam(*args, **kwargs):
        return TranscriptResult(
            text="Need a website in 2 weeks",
            language="en-IN",
            provider="sarvam",
            model="saarika:v2.5",
        )

    monkeypatch.setattr(router, "_transcribe_groq", fail_groq)
    monkeypatch.setattr(router, "_transcribe_sarvam", ok_sarvam)

    res = await router.transcribe(b"fake-webm-bytes")
    assert res.provider == "sarvam"
    assert "website" in res.text


@pytest.mark.asyncio
async def test_tts_falls_back_to_edge_when_sarvam_missing_or_rate_limited(monkeypatch):
    settings = Settings(
        _env_file=None,
        DEFAULT_TTS_PROVIDER="Bulbul as default; edge-tts as fallback if it expires",
        SARVAM_API_KEYS="",
    )
    router = ProviderRouter(settings=settings)

    async def fake_edge(text: str, voice: str) -> TTSResult:
        return TTSResult(
            audio_bytes=b"ID3-fake-mp3",
            media_type="audio/mpeg",
            provider="edge-tts",
            voice=voice,
        )

    monkeypatch.setattr(router, "_tts_edge", fake_edge)
    res = await router.synthesize("Hello client", voice="en-IN")
    assert res.provider == "edge-tts"
    assert res.voice == "en-IN-NeerjaNeural"
    assert res.audio_bytes == b"ID3-fake-mp3"


@pytest.mark.asyncio
async def test_embeddings_fall_back_from_gemini_to_hf():
    def handler(request: httpx.Request) -> httpx.Response:
        if "generativelanguage.googleapis.com" in str(request.url):
            return httpx.Response(status_code=429, json={"error": "rate limited"})
        if "huggingface.co" in str(request.url):
            return httpx.Response(status_code=200, json=[[0.1] * 384])
        return httpx.Response(status_code=404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        settings = Settings(
            _env_file=None,
            HF_TOKENS="hf1",
            GEMINI_API_KEYS="gem1",
        )
        router = ProviderRouter(
            settings=settings,
            pool_registry=KeyPoolRegistry(settings),
            http_client=client,
        )
        vectors = await router.embed_texts(["scope document"])
        assert len(vectors) == 1
        assert len(vectors[0]) == 384


def test_speech_endpoints_transcribe_and_tts(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    app = create_app()

    with TestClient(app) as client:
        # Empty file -> 400
        empty_res = client.post(
            "/api/transcribe",
            files={"file": ("empty.webm", b"", "audio/webm")},
        )
        assert empty_res.status_code == 400

        async def mock_transcribe(*args, **kwargs):
            return TranscriptResult(
                text="Build a booking portal in 3 weeks",
                language="en",
                provider="groq",
                model="whisper-large-v3-turbo",
            )

        async def mock_synthesize(*args, **kwargs):
            return TTSResult(
                audio_bytes=base64.b64decode("SUQz"),
                media_type="audio/mpeg",
                provider="edge-tts",
                voice="en-IN-NeerjaNeural",
            )

        monkeypatch.setattr(app.state.router, "transcribe", mock_transcribe)
        monkeypatch.setattr(app.state.router, "synthesize", mock_synthesize)

        ok_stt = client.post(
            "/api/transcribe",
            files={"file": ("clip.webm", b"webmdata", "audio/webm")},
        )
        assert ok_stt.status_code == 200
        assert ok_stt.json()["provider"] == "groq"
        assert "booking portal" in ok_stt.json()["text"]

        ok_tts = client.post("/api/tts", json={"text": "What is your budget?"})
        assert ok_tts.status_code == 200
        assert ok_tts.headers["x-tts-provider"] == "edge-tts"
        assert ok_tts.headers["content-type"] == "audio/mpeg"

    get_settings.cache_clear()
