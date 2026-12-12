"""Multi-provider AI & Speech router with automatic KeyPool rotation and fallback."""

from __future__ import annotations

import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

import edge_tts
import httpx
import structlog
from groq import AsyncGroq
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from backend.config import Settings, get_settings
from backend.core.key_pool import KeyPool, KeyPoolRegistry, ProviderExhaustedError
from backend.core.observability import build_langchain_callbacks

logger = structlog.get_logger(__name__)

EDGE_VOICE_BY_LANG: dict[str, str] = {
    "en": "en-IN-NeerjaNeural",
    "en-in": "en-IN-NeerjaNeural",
    "en-us": "en-US-AriaNeural",
    "hi": "hi-IN-SwaraNeural",
    "hi-in": "hi-IN-SwaraNeural",
    "kn": "kn-IN-SapnaNeural",
    "kn-in": "kn-IN-SapnaNeural",
    "ta": "ta-IN-PallaviNeural",
    "ta-in": "ta-IN-PallaviNeural",
    "te": "te-IN-ShrutiNeural",
    "te-in": "te-IN-ShrutiNeural",
    "mr": "mr-IN-AarohiNeural",
    "mr-in": "mr-IN-AarohiNeural",
    "bn": "bn-IN-TanishaaNeural",
    "bn-in": "bn-IN-TanishaaNeural",
    "gu": "gu-IN-DhwaniNeural",
    "gu-in": "gu-IN-DhwaniNeural",
    "ml": "ml-IN-SobhanaNeural",
    "ml-in": "ml-IN-SobhanaNeural",
}

DEFAULT_ELEVENLABS_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel


@dataclass
class LLMResult:
    """Result returned by ProviderRouter.invoke_llm."""

    output: Any
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0


def _extract_token_usage(raw_message: Any) -> tuple[int, int, int, int]:
    """Extract (input_tokens, output_tokens, cached_tokens, total_tokens) from LangChain responses."""
    if raw_message is None:
        return 0, 0, 0, 0

    usage = getattr(raw_message, "usage_metadata", None)
    if isinstance(usage, dict):
        inp = int(usage.get("input_tokens") or 0)
        out = int(usage.get("output_tokens") or 0)
        tot = int(usage.get("total_tokens") or (inp + out))
        details = usage.get("input_token_details") or {}
        cached = int(details.get("cache_read") or 0) if isinstance(details, dict) else 0
        return inp, out, cached, tot

    resp_meta = getattr(raw_message, "response_metadata", None)
    if isinstance(resp_meta, dict):
        token_usage = resp_meta.get("token_usage") or resp_meta.get("usage")
        if isinstance(token_usage, dict):
            inp = int(token_usage.get("prompt_tokens") or token_usage.get("input_tokens") or 0)
            out = int(token_usage.get("completion_tokens") or token_usage.get("output_tokens") or 0)
            tot = int(token_usage.get("total_tokens") or (inp + out))
            details = token_usage.get("prompt_tokens_details") or {}
            cached = int(details.get("cached_tokens") or 0) if isinstance(details, dict) else 0
            return inp, out, cached, tot

    return 0, 0, 0, 0


@dataclass
class TranscriptResult:
    """Result returned by ProviderRouter.transcribe."""

    text: str
    language: str
    provider: str
    model: str


@dataclass
class TTSResult:
    """Result returned by ProviderRouter.synthesize."""

    audio_bytes: bytes
    media_type: str
    provider: str
    voice: str


def resolve_edge_voice(voice_or_lang: str | None) -> str:
    """Resolve an edge-tts Neural voice from either a full voice name or language code."""
    if not voice_or_lang:
        return EDGE_VOICE_BY_LANG["en-in"]
    cleaned = voice_or_lang.strip()
    if "Neural" in cleaned:
        return cleaned
    return EDGE_VOICE_BY_LANG.get(cleaned.lower(), EDGE_VOICE_BY_LANG["en-in"])


def parse_default_tts_chain(raw_setting: str, override: str | None = None) -> list[str]:
    """Build ordered TTS provider chain from settings or explicit request override."""
    if override:
        choice = override.strip().lower()
        if choice in {"sarvam", "bulbul"}:
            return ["sarvam", "edge-tts"]
        if choice == "elevenlabs":
            return ["elevenlabs", "edge-tts"]
        if choice == "edge-tts":
            return ["edge-tts"]

    text = raw_setting.strip().lower()
    if "bulbul" in text or "sarvam" in text:
        return ["sarvam", "edge-tts"]
    if "elevenlabs" in text:
        return ["elevenlabs", "edge-tts"]
    return ["edge-tts"]


def _extract_status_code(exc: Exception) -> int | None:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    return None


def _extract_retry_after(exc: Exception, default: float = 60.0) -> float:
    if isinstance(exc, httpx.HTTPStatusError):
        header = exc.response.headers.get("retry-after")
        if header:
            try:
                return float(header)
            except ValueError:
                return default
    return default


def _is_model_not_found_error(status: int | None, msg: str) -> bool:
    if status == 404:
        return True
    lowered = msg.lower()
    return "model_not_found" in lowered or "not_found" in lowered


def _is_permanent_auth_or_quota_error(status: int | None, msg: str) -> bool:
    if status in {401, 402, 403}:
        return True
    lowered = msg.lower()
    return any(
        token in lowered
        for token in (
            "invalid_api_key",
            "api key not valid",
            "unauthorized",
            "insufficient_quota",
            "credit balance is too low",
        )
    )


async def execute_with_pool[T](
    pool: KeyPool,
    operation: Callable[[str], Awaitable[T]],
) -> T:
    """Execute an async provider call rotating across all available keys in the pool."""
    attempts = len(pool)
    if attempts == 0:
        raise ProviderExhaustedError(pool.provider, "no keys configured")

    last_exc: Exception | None = None
    for _ in range(attempts):
        key = await pool.acquire()
        try:
            result = await operation(key)
        except Exception as exc:  # classifies arbitrary SDK/HTTP failures
            last_exc = exc
            status = _extract_status_code(exc)
            msg = str(exc)
            if _is_model_not_found_error(status, msg):
                logger.warning(
                    "provider_model_unavailable",
                    provider=pool.provider,
                    status=status,
                    error=msg[:160],
                )
                raise ProviderExhaustedError(
                    pool.provider, f"model unavailable: {msg[:160]}"
                ) from exc
            if _is_permanent_auth_or_quota_error(status, msg):
                await pool.mark_exhausted(key, reason=msg[:160])
            elif status == 429 or "rate" in msg.lower() or "resource_exhausted" in msg.lower():
                await pool.mark_rate_limited(
                    key, retry_after=_extract_retry_after(exc, 60.0), reason=msg[:160]
                )
            else:
                await pool.mark_rate_limited(key, retry_after=10.0, reason=msg[:160])
            logger.warning(
                "provider_key_failed",
                provider=pool.provider,
                status=status,
                error=msg[:160],
            )
            continue

        await pool.mark_success(key)
        return result

    raise ProviderExhaustedError(pool.provider, str(last_exc)[:200] if last_exc else "all keys failed")


class ProviderRouter:
    """Routes LLM, STT, TTS, and Embedding requests across multi-key provider chains."""

    def __init__(
        self,
        settings: Settings | None = None,
        pool_registry: KeyPoolRegistry | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.pools = pool_registry or KeyPoolRegistry(self.settings)
        self._external_http = http_client

    async def invoke_llm(
        self,
        messages: list[BaseMessage],
        *,
        tier: Literal["fast", "reasoning"] = "reasoning",
        structured_schema: type[Any] | None = None,
        temperature: float = 0.2,
    ) -> LLMResult:
        """Invoke an LLM across Groq -> Gemini fallback chains with optional structured output."""
        chain: list[tuple[str, str]]
        if tier == "fast":
            chain = [
                ("groq", self.settings.groq_fast_model),
                ("gemini", self.settings.gemini_model),
            ]
        else:
            chain = [
                ("groq", self.settings.groq_reasoning_model),
                ("groq", self.settings.groq_fast_model),
                ("gemini", self.settings.gemini_model),
            ]

        callbacks = build_langchain_callbacks(self.settings)
        config = {"callbacks": callbacks} if callbacks else None
        max_tokens = (
            self.settings.llm_fast_max_tokens
            if tier == "fast"
            else self.settings.llm_reasoning_max_tokens
        )
        errors: list[str] = []

        for provider_name, model_name in chain:
            pool = self.pools.get(provider_name)
            if len(pool) == 0:
                continue

            async def _call(api_key: str, prov: str = provider_name, mod: str = model_name) -> Any:
                try:
                    llm = self._build_chat_model(
                        prov, mod, api_key, temperature, max_tokens=max_tokens
                    )
                except TypeError:
                    # Preserve compatibility with 4-argument test monkeypatches.
                    llm = self._build_chat_model(prov, mod, api_key, temperature)
                if structured_schema is not None:
                    if prov == "groq":
                        runnable = llm.with_structured_output(
                            structured_schema, method="json_schema", include_raw=True
                        )
                    else:
                        runnable = llm.with_structured_output(structured_schema, include_raw=True)
                else:
                    runnable = llm
                return await runnable.ainvoke(messages, config=config)

            try:
                raw_result = await execute_with_pool(pool, _call)
                if (
                    structured_schema is not None
                    and isinstance(raw_result, dict)
                    and "parsed" in raw_result
                ):
                    if raw_result.get("parsing_error") is not None and raw_result.get("parsed") is None:
                        raise ValueError(
                            f"Structured output parsing failed: {raw_result['parsing_error']}"
                        )
                    output = raw_result["parsed"]
                    inp, out, cached, tot = _extract_token_usage(raw_result.get("raw"))
                else:
                    output = raw_result
                    inp, out, cached, tot = _extract_token_usage(raw_result)

                if tot > 0:
                    logger.info(
                        "llm_token_usage",
                        provider=provider_name,
                        model=model_name,
                        tier=tier,
                        input_tokens=inp,
                        output_tokens=out,
                        cached_tokens=cached,
                        total_tokens=tot,
                    )
                return LLMResult(
                    output=output,
                    provider=provider_name,
                    model=model_name,
                    input_tokens=inp,
                    output_tokens=out,
                    cached_tokens=cached,
                    total_tokens=tot,
                )
            except ProviderExhaustedError as exc:
                errors.append(str(exc))

        raise RuntimeError(f"All LLM providers failed: {'; '.join(errors) or 'no keys configured'}")

    def _build_chat_model(
        self,
        provider: str,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int | None = None,
    ) -> BaseChatModel:
        if provider == "groq":
            kwargs: dict[str, Any] = {
                "api_key": api_key,
                "model": model,
                "temperature": temperature,
            }
            if max_tokens is not None:
                kwargs["max_tokens"] = max_tokens
            return ChatGroq(**kwargs)
        if provider == "gemini":
            kwargs = {
                "google_api_key": api_key,
                "model": model,
                "temperature": temperature,
            }
            if max_tokens is not None:
                kwargs["max_output_tokens"] = max_tokens
            return ChatGoogleGenerativeAI(**kwargs)
        raise ValueError(f"Unsupported chat provider: {provider}")

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        language: str | None = None,
        preferred_provider: str | None = None,
    ) -> TranscriptResult:
        """Transcribe audio using Groq Whisper -> Sarvam -> Gemini Flash."""
        order = ["groq", "sarvam", "gemini"]
        if preferred_provider and preferred_provider in order:
            order = [preferred_provider] + [p for p in order if p != preferred_provider]

        errors: list[str] = []
        for provider_name in order:
            pool = self.pools.get(provider_name)
            if len(pool) == 0:
                continue
            try:
                if provider_name == "groq":
                    return await execute_with_pool(
                        pool,
                        lambda k: self._transcribe_groq(k, audio_bytes, filename, language),
                    )
                if provider_name == "sarvam":
                    return await execute_with_pool(
                        pool,
                        lambda k: self._transcribe_sarvam(
                            k, audio_bytes, filename, content_type, language
                        ),
                    )
                if provider_name == "gemini":
                    return await execute_with_pool(
                        pool,
                        lambda k: self._transcribe_gemini(k, audio_bytes, content_type),
                    )
            except ProviderExhaustedError as exc:
                errors.append(str(exc))

        raise RuntimeError(f"All STT providers failed: {'; '.join(errors) or 'no keys configured'}")

    async def _transcribe_groq(
        self, api_key: str, audio_bytes: bytes, filename: str, language: str | None
    ) -> TranscriptResult:
        client = AsyncGroq(api_key=api_key)
        kwargs: dict[str, Any] = {
            "file": (filename, audio_bytes),
            "model": "whisper-large-v3-turbo",
            "response_format": "verbose_json",
        }
        if language and language.lower() != "auto":
            kwargs["language"] = language.split("-")[0]
        resp = await client.audio.transcriptions.create(**kwargs)
        text = getattr(resp, "text", "") or ""
        detected_lang = getattr(resp, "language", None) or language or "en"
        return TranscriptResult(
            text=text.strip(),
            language=detected_lang,
            provider="groq",
            model="whisper-large-v3-turbo",
        )

    async def _transcribe_sarvam(
        self,
        api_key: str,
        audio_bytes: bytes,
        filename: str,
        content_type: str,
        language: str | None,
    ) -> TranscriptResult:
        data: dict[str, str] = {"model": "saarika:v2.5"}
        if language and language.lower() != "auto":
            data["language_code"] = language if "-" in language else f"{language}-IN"
        async with self._get_http_client() as client:
            resp = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": api_key},
                files={"file": (filename, audio_bytes, content_type)},
                data=data,
            )
            resp.raise_for_status()
            payload = resp.json()
        return TranscriptResult(
            text=(payload.get("transcript") or "").strip(),
            language=payload.get("language_code") or language or "en-IN",
            provider="sarvam",
            model="saarika:v2.5",
        )

    async def _transcribe_gemini(
        self, api_key: str, audio_bytes: bytes, content_type: str
    ) -> TranscriptResult:
        encoded = base64.b64encode(audio_bytes).decode("ascii")
        model = self.settings.gemini_model
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={api_key}"
        )
        body = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                "Transcribe this audio accurately in its original language. "
                                "Return only the spoken transcript without commentary."
                            )
                        },
                        {"inline_data": {"mime_type": content_type, "data": encoded}},
                    ]
                }
            ]
        }
        async with self._get_http_client() as client:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            payload = resp.json()
        parts = payload.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        return TranscriptResult(
            text=text, language="auto", provider="gemini", model=model
        )

    async def synthesize(
        self,
        text: str,
        *,
        voice: str | None = None,
        provider: str | None = None,
    ) -> TTSResult:
        """Synthesize speech via configured TTS chain (Sarvam/ElevenLabs -> edge-tts)."""
        chain = parse_default_tts_chain(self.settings.default_tts_provider, override=provider)
        errors: list[str] = []

        for prov in chain:
            if prov == "sarvam":
                pool = self.pools.get("sarvam")
                if len(pool) == 0:
                    continue
                try:
                    return await execute_with_pool(
                        pool, lambda k: self._tts_sarvam(k, text, voice or "anushka")
                    )
                except ProviderExhaustedError as exc:
                    errors.append(str(exc))
            elif prov == "elevenlabs":
                pool = self.pools.get("elevenlabs")
                if len(pool) == 0:
                    continue
                try:
                    return await execute_with_pool(
                        pool,
                        lambda k: self._tts_elevenlabs(
                            k, text, voice or DEFAULT_ELEVENLABS_VOICE_ID
                        ),
                    )
                except ProviderExhaustedError as exc:
                    errors.append(str(exc))
            elif prov == "edge-tts":
                return await self._tts_edge(text, resolve_edge_voice(voice))

        raise RuntimeError(f"All TTS providers failed: {'; '.join(errors)}")

    async def _tts_sarvam(self, api_key: str, text: str, speaker: str) -> TTSResult:
        async with self._get_http_client() as client:
            resp = await client.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={"api-subscription-key": api_key},
                json={
                    "inputs": [text[:1500]],
                    "target_language_code": "en-IN",
                    "speaker": speaker,
                    "model": "bulbul:v2",
                },
            )
            resp.raise_for_status()
            payload = resp.json()
        audios = payload.get("audios") or []
        if not audios:
            raise RuntimeError("Sarvam TTS returned empty audio list")
        return TTSResult(
            audio_bytes=base64.b64decode(audios[0]),
            media_type="audio/wav",
            provider="sarvam",
            voice=speaker,
        )

    async def _tts_elevenlabs(self, api_key: str, text: str, voice_id: str) -> TTSResult:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        async with self._get_http_client() as client:
            resp = await client.post(
                url,
                headers={"xi-api-key": api_key, "Accept": "audio/mpeg"},
                json={"text": text[:2500], "model_id": "eleven_multilingual_v2"},
            )
            resp.raise_for_status()
            audio = resp.content
        return TTSResult(
            audio_bytes=audio,
            media_type="audio/mpeg",
            provider="elevenlabs",
            voice=voice_id,
        )

    async def _tts_edge(self, text: str, voice: str) -> TTSResult:
        communicate = edge_tts.Communicate(text, voice)
        chunks: list[bytes] = []
        async for event in communicate.stream():
            if event.get("type") == "audio":
                chunks.append(event["data"])
        return TTSResult(
            audio_bytes=b"".join(chunks),
            media_type="audio/mpeg",
            provider="edge-tts",
            voice=voice,
        )

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate 384-dim embeddings via Gemini Embedding -> Hugging Face fallback."""
        if not texts:
            return []

        errors: list[str] = []
        gem_pool = self.pools.get("gemini")
        if len(gem_pool) > 0:
            try:
                return await execute_with_pool(gem_pool, lambda k: self._embed_gemini(k, texts))
            except ProviderExhaustedError as exc:
                errors.append(str(exc))

        hf_pool = self.pools.get("huggingface")
        if len(hf_pool) > 0:
            try:
                return await execute_with_pool(hf_pool, lambda k: self._embed_hf(k, texts))
            except ProviderExhaustedError as exc:
                errors.append(str(exc))

        raise RuntimeError(
            f"All embedding providers failed: {'; '.join(errors) or 'no keys configured'}"
        )

    async def _embed_hf(self, token: str, texts: list[str]) -> list[list[float]]:
        url = (
            "https://router.huggingface.co/hf-inference/models/"
            "BAAI/bge-small-en-v1.5/pipeline/feature-extraction"
        )
        async with self._get_http_client() as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {token}"},
                json={"inputs": texts, "options": {"wait_for_model": True}},
            )
            resp.raise_for_status()
            data = resp.json()
        if data and isinstance(data[0], float):
            return [data]
        return data

    async def _embed_gemini(self, api_key: str, texts: list[str]) -> list[list[float]]:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-embedding-001:batchEmbedContents?key={api_key}"
        )
        requests_payload = [
            {
                "model": "models/gemini-embedding-001",
                "content": {"parts": [{"text": t}]},
                "outputDimensionality": 384,
            }
            for t in texts
        ]
        async with self._get_http_client() as client:
            resp = await client.post(url, json={"requests": requests_payload})
            resp.raise_for_status()
            data = resp.json()
        return [item["values"] for item in data["embeddings"]]

    def _get_http_client(self) -> _HttpClientContext:
        return _HttpClientContext(self._external_http)


class _HttpClientContext:
    """Reuses an injected AsyncClient (tests/pooling) or manages a short-lived one."""

    def __init__(self, client: httpx.AsyncClient | None) -> None:
        self._external = client
        self._owned: httpx.AsyncClient | None = None

    async def __aenter__(self) -> httpx.AsyncClient:
        if self._external is not None:
            return self._external
        self._owned = httpx.AsyncClient(timeout=45.0)
        return self._owned

    async def __aexit__(self, *args: object) -> None:
        if self._owned is not None:
            await self._owned.aclose()
            self._owned = None
