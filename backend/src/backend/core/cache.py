"""Demo fixture cache and exact-match Postgres/LRU response cache for WhatElse."""

from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
import structlog

from backend.db.repositories import SessionRepository

logger = structlog.get_logger(__name__)

DEFAULT_DEMO_CACHE_DIR = (
    Path(__file__).resolve().parents[1] / "agents" / "demo_cache"
)


def normalize_text(text: str) -> str:
    """Canonicalize transcript text for deterministic exact-hash caching."""
    return " ".join(text.strip().lower().split())


def build_cache_key(
    *,
    prompt_version: str,
    override_use_case: str | None,
    model_signature: str,
    transcript: str,
) -> str:
    """Compute a deterministic SHA-256 cache key for a session run."""
    canonical = "|".join(
        [
            prompt_version.strip(),
            (override_use_case or "auto").strip().lower(),
            model_signature.strip(),
            normalize_text(transcript),
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class CacheStats:
    """In-process telemetry counters for demo and exact-match caching."""

    demo_hits: int = 0
    response_hits: int = 0
    misses: int = 0
    tokens_saved: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "demo_hits": self.demo_hits,
            "response_hits": self.response_hits,
            "misses": self.misses,
            "tokens_saved": self.tokens_saved,
        }


class DemoFixtureCache:
    """Loads committed JSON demo fixtures for zero-token demo & UI testing."""

    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or DEFAULT_DEMO_CACHE_DIR
        self._by_norm_text: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> None:
        """Load all *.json fixtures from the demo_cache directory."""
        self._by_norm_text.clear()
        if not self.cache_dir.exists():
            return
        for path in sorted(self.cache_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                transcript = str(data.get("transcript") or "")
                if transcript.strip():
                    self._by_norm_text[normalize_text(transcript)] = data
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("demo_fixture_load_failed", path=str(path), error=str(exc))

    def __len__(self) -> int:
        return len(self._by_norm_text)

    def is_demo_transcript(self, transcript: str) -> bool:
        """Return True if transcript matches a known demo preset."""
        return normalize_text(transcript) in self._by_norm_text

    def match(
        self,
        transcript: str,
        *,
        override_use_case: str | None = None,
    ) -> dict[str, Any] | None:
        """Return a deep-copied demo fixture when transcript (and optional override) match."""
        fixture = self._by_norm_text.get(normalize_text(transcript))
        if fixture is None:
            return None
        if override_use_case and override_use_case != fixture.get("use_case_id"):
            return None
        return json.loads(json.dumps(fixture))


class ResponseCache:
    """Best-effort exact-match response cache backed by Neon Postgres with LRU fallback."""

    def __init__(
        self,
        repo: SessionRepository | None = None,
        *,
        demo_cache: DemoFixtureCache | None = None,
        max_memory_entries: int = 256,
        ttl_seconds: int = 86400 * 7,
    ) -> None:
        self.repo = repo
        self.demo_cache = demo_cache or DemoFixtureCache()
        self.max_memory_entries = max_memory_entries
        self.ttl_seconds = ttl_seconds
        self._memory: OrderedDict[str, tuple[float | None, dict[str, Any]]] = OrderedDict()
        self.stats = CacheStats()

    def _get_memory(self, cache_key: str) -> dict[str, Any] | None:
        entry = self._memory.get(cache_key)
        if entry is None:
            return None
        expires_at, payload = entry
        if expires_at is not None and time.monotonic() >= expires_at:
            self._memory.pop(cache_key, None)
            return None
        self._memory.move_to_end(cache_key)
        return json.loads(json.dumps(payload))

    def _set_memory(self, cache_key: str, payload: dict[str, Any]) -> None:
        expires_at = (
            time.monotonic() + self.ttl_seconds if self.ttl_seconds > 0 else None
        )
        self._memory[cache_key] = (expires_at, json.loads(json.dumps(payload)))
        self._memory.move_to_end(cache_key)
        while len(self._memory) > self.max_memory_entries:
            self._memory.popitem(last=False)

    async def get(self, cache_key: str) -> dict[str, Any] | None:
        """Look up a cached response in memory first, then Neon Postgres."""
        mem_hit = self._get_memory(cache_key)
        if mem_hit is not None:
            self.stats.response_hits += 1
            self.stats.tokens_saved += int(mem_hit.get("tokens_used", 0))
            return mem_hit

        if self.repo is not None and self.repo.pool is not None:
            try:
                row = await self.repo.get_cached_response(cache_key)
                if row and isinstance(row.get("payload"), dict):
                    payload = dict(row["payload"])
                    self._set_memory(cache_key, payload)
                    self.stats.response_hits += 1
                    self.stats.tokens_saved += int(payload.get("tokens_used", 0))
                    return payload
            except (psycopg.Error, OSError, ValueError) as exc:
                logger.warning("response_cache_get_failed", error=str(exc)[:160])

        return None

    async def set(
        self,
        *,
        cache_key: str,
        use_case_id: str,
        prompt_version: str,
        model_id: str,
        payload: dict[str, Any],
    ) -> None:
        """Persist a completed/interrupt replay snapshot to memory and Postgres."""
        self._set_memory(cache_key, payload)
        if self.repo is not None and self.repo.pool is not None:
            try:
                await self.repo.set_cached_response(
                    cache_key=cache_key,
                    use_case_id=use_case_id,
                    prompt_version=prompt_version,
                    model_id=model_id,
                    payload=payload,
                    ttl_seconds=self.ttl_seconds,
                )
            except (psycopg.Error, OSError, ValueError) as exc:
                logger.warning("response_cache_set_failed", error=str(exc)[:160])
