"""Speech-to-Text and Text-to-Speech FastAPI endpoints."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from backend.core.providers import ProviderRouter
from backend.languages import DIRECT, LANGUAGES, canonical, detect

MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB Groq Whisper upload cap

router = APIRouter(prefix="/api", tags=["speech"])


class TTSRequest(BaseModel):
    """Payload for POST /api/tts."""

    text: str = Field(..., min_length=1, max_length=5000)
    language: str | None = None
    voice: str | None = None
    provider: str | None = None


def _get_router(request: Request) -> ProviderRouter:
    provider_router = getattr(request.app.state, "router", None)
    if provider_router is None:
        provider_router = ProviderRouter()
        request.app.state.router = provider_router
    return provider_router


@router.post("/transcribe")
async def transcribe_audio(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    language: Annotated[str | None, Form()] = None,
    provider: Annotated[str | None, Form()] = None,
) -> dict:
    """Transcribe native speech and distinguish hints from recognition results."""
    if language and language != "auto":
        language = canonical(language)
        if not language:
            raise HTTPException(422, "Unsupported language")
    audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Audio file exceeds 25 MB limit. Please split or trim the recording.",
        )

    provider_router = _get_router(request)
    try:
        result = await provider_router.transcribe(
            audio_bytes,
            filename=file.filename or "audio.webm",
            content_type=file.content_type or "audio/webm",
            language=language or "auto",
            preferred_provider=provider,
        )
    except RuntimeError as exc:
        raise HTTPException(
            502, "Transcription unavailable. Retry or enter text."
        ) from exc

    if not result.text.strip():
        raise HTTPException(422, "No speech detected. Try recording again.")
    detected = canonical(result.language) if language in {None, "auto"} else None
    return {
        "text": result.text,
        "language": canonical(language) or detected or detect(result.text) or "auto",
        "confidence": result.confidence if detected else None,
        "provider": result.provider,
        "model": result.model,
    }


@router.post("/tts")
async def synthesize_speech(request: Request, payload: TTSRequest) -> Response:
    """Synthesize speech audio via configured TTS provider chain (fallback: edge-tts)."""
    provider_router = _get_router(request)
    language = canonical(payload.language)
    if payload.language and language not in DIRECT:
        raise HTTPException(422, "No matching voice for this language")
    try:
        result = await provider_router.synthesize(
            payload.text,
            voice=language or payload.voice,
            provider=payload.provider
            or ("sarvam" if language and language != "en-IN" else None),
        )
    except RuntimeError as exc:
        raise HTTPException(502, "Speech playback unavailable") from exc

    return Response(
        content=result.audio_bytes,
        media_type=result.media_type,
        headers={
            "X-TTS-Provider": result.provider,
            "X-TTS-Voice": result.voice,
        },
    )


class TextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class TranslationRequest(TextRequest):
    source: str
    target: str


@router.get("/languages")
async def languages():
    return [
        {"code": code, "name": name, "native": native, "direct": code in DIRECT}
        for code, (name, native) in LANGUAGES.items()
    ]


@router.post("/detect-language")
async def detect_language(payload: TextRequest):
    return {"language": detect(payload.text)}


@router.post("/translate")
async def translate(request: Request, payload: TranslationRequest):
    source, target = canonical(payload.source), canonical(payload.target)
    if not source or not target:
        raise HTTPException(422, "Unsupported language")
    remaining = payload.text.strip()
    parts = []
    try:
        while remaining:
            end = min(len(remaining), 2000)
            if end < len(remaining):
                boundary = remaining.rfind(" ", 1500, end)
                if boundary > 0:
                    end = boundary
            parts.append(
                await _get_router(request).translate(remaining[:end], source, target)
            )
            remaining = remaining[end:].lstrip()
    except RuntimeError as exc:
        raise HTTPException(
            502, "Translation unavailable. Original text retained."
        ) from exc
    return {"text": " ".join(parts)}
