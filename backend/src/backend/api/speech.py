"""Speech-to-Text and Text-to-Speech FastAPI endpoints."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from backend.core.providers import ProviderRouter

MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB Groq Whisper upload cap

router = APIRouter(prefix="/api", tags=["speech"])


class TTSRequest(BaseModel):
    """Payload for POST /api/tts."""

    text: str = Field(..., min_length=1, max_length=5000)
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
    """Transcribe an uploaded audio file via Groq Whisper -> Sarvam -> Gemini."""
    audio_bytes = await file.read()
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
            language=language,
            preferred_provider=provider,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        "text": result.text,
        "language": result.language,
        "provider": result.provider,
        "model": result.model,
    }


@router.post("/tts")
async def synthesize_speech(request: Request, payload: TTSRequest) -> Response:
    """Synthesize speech audio via configured TTS provider chain (fallback: edge-tts)."""
    provider_router = _get_router(request)
    try:
        result = await provider_router.synthesize(
            payload.text,
            voice=payload.voice,
            provider=payload.provider,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return Response(
        content=result.audio_bytes,
        media_type=result.media_type,
        headers={
            "X-TTS-Provider": result.provider,
            "X-TTS-Voice": result.voice,
        },
    )
