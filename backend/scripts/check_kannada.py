"""Opt-in paid smoke check with synthetic data only. Run via uv run python scripts/check_kannada.py."""

import asyncio
import logging
import os
import re
import sys

import httpx
import structlog
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from backend.config import Settings, get_settings
from backend.core.providers import ProviderRouter
from backend.languages import Preferences


class Check(BaseModel):
    budget_inr: int
    question: str


async def main():
    # Only one key per provider, no tracing, and no retries across providers.
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    logging.disable(logging.CRITICAL)
    structlog.configure(
        wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL)
    )
    configured = get_settings()
    provider = sys.argv[1] if len(sys.argv) > 1 else "sarvam"
    keys = {
        "sarvam": configured.sarvam_api_keys,
        "groq": configured.groq_api_keys,
        "gemini": configured.gemini_api_keys,
    }[provider]
    if not keys:
        raise SystemExit("Missing provider key")
    settings = Settings(
        _env_file=None,
        GROQ_API_KEYS="",
        GEMINI_API_KEYS="",
        SARVAM_API_KEYS="",
        OBSERVABILITY_PROVIDER="none",
        LLM_FAST_MAX_TOKENS=128,
        GEMINI_MODEL=configured.gemini_model,
    )
    setattr(settings, f"{provider}_api_keys_raw", keys[0])

    async def report(response):
        print(response.request.url.path, response.status_code)
        if response.status_code == 400:
            await response.aread()
            print(response.json().get("error", {}).get("code"))

    client = httpx.AsyncClient(event_hooks={"response": [report]}, timeout=30)
    router = ProviderRouter(settings, http_client=client)
    sample = "ವೆಬ್‌ಸೈಟ್ ಬಜೆಟ್ ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ, ಅರವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ."
    try:
        if "--translate" in sys.argv:
            print(await router.translate("When is the deadline?", "en-IN", "kn-IN"))
            return 0
        if "--speech" in sys.argv:
            audio = await router.synthesize(sample, voice="kn-IN", provider="sarvam")
            print("Voice", audio.provider)
            transcript = await router.transcribe(
                audio.audio_bytes,
                filename="sample.wav",
                content_type=audio.media_type,
                language="auto",
            )
            print("Speech", transcript.model, transcript.language, transcript.text)
            assert transcript.language == "kn-IN"
            return 0
        result = await router.invoke_llm(
            [
                SystemMessage(
                    content="Extract the corrected budget. Ask one short question about the missing deadline."
                ),
                HumanMessage(content=sample),
            ],
            tier="fast",
            structured_schema=Check,
            language_context=Preferences().resolve(sample),
        )
        print(provider, result.model, result.output, "tokens", result.total_tokens)
        assert result.output.budget_inr == 60000
        assert re.search(
            "ಯಾವಾಗ|ದಿನಾಂಕ|ಗಡುವು|ಸಮಯ|ಅವಧಿ|ಎಷ್ಟು ದಿನ|ಯಾವ ದಿನ", result.output.question
        )
        assert "?" in result.output.question
    except (RuntimeError, AssertionError, ValueError) as exc:
        print("Check failed", type(exc).__name__)
        return 1
    finally:
        await client.aclose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
