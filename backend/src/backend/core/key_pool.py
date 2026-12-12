"""Thread/async-safe multi-account API key pool with cooldown and exhaustion tracking."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from backend.config import Settings


class ProviderExhaustedError(RuntimeError):
    """Raised when a provider has zero active (non-cooling, non-exhausted) keys."""

    def __init__(self, provider: str, detail: str = "") -> None:
        self.provider = provider
        msg = f"No active API keys remaining for provider '{provider}'"
        if detail:
            msg = f"{msg}: {detail}"
        super().__init__(msg)


@dataclass
class KeyEntry:
    """Runtime health state for a single provider API key."""

    key: str
    cooldown_until: float = 0.0
    exhausted: bool = False
    success_count: int = 0
    error_count: int = 0
    last_error: str = ""

    def is_available(self, now: float) -> bool:
        """Return True when the key is neither permanently exhausted nor cooling down."""
        return not self.exhausted and self.cooldown_until <= now


class KeyPool:
    """Round-robin key pool with automatic rate-limit cooldown and failure tracking."""

    def __init__(
        self,
        provider: str,
        keys: list[str],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.provider = provider
        self._clock = clock
        self._entries = [KeyEntry(key=k) for k in keys if k.strip()]
        self._cursor = 0
        self._lock = asyncio.Lock()

    def __len__(self) -> int:
        return len(self._entries)

    async def acquire(self) -> str:
        """Return the next available key in round-robin order or raise ProviderExhaustedError."""
        async with self._lock:
            total = len(self._entries)
            if total == 0:
                raise ProviderExhaustedError(self.provider, "no keys configured")

            now = self._clock()
            for offset in range(total):
                idx = (self._cursor + offset) % total
                entry = self._entries[idx]
                if entry.is_available(now):
                    self._cursor = (idx + 1) % total
                    return entry.key

            cooling = sum(1 for e in self._entries if not e.exhausted)
            if cooling > 0:
                soonest = min(e.cooldown_until - now for e in self._entries if not e.exhausted)
                raise ProviderExhaustedError(
                    self.provider, f"all keys cooling down ({max(0.0, soonest):.1f}s)"
                )
            raise ProviderExhaustedError(self.provider, "all keys marked exhausted")

    async def mark_success(self, key: str) -> None:
        """Record a successful call for a key."""
        async with self._lock:
            entry = self._find(key)
            if entry:
                entry.success_count += 1
                entry.cooldown_until = 0.0

    async def mark_rate_limited(
        self, key: str, retry_after: float = 60.0, reason: str = "429 rate limit"
    ) -> None:
        """Put a key into temporary cooldown after a 429 or transient overload."""
        async with self._lock:
            entry = self._find(key)
            if entry:
                entry.error_count += 1
                entry.last_error = reason
                entry.cooldown_until = self._clock() + max(1.0, retry_after)

    async def mark_exhausted(self, key: str, reason: str = "unauthorized or quota exhausted") -> None:
        """Disable a key for the current process lifecycle (401/402/invalid key)."""
        async with self._lock:
            entry = self._find(key)
            if entry:
                entry.error_count += 1
                entry.last_error = reason
                entry.exhausted = True

    def status(self) -> dict[str, int]:
        """Return non-sensitive pool availability counts for diagnostics."""
        now = self._clock()
        active = sum(1 for e in self._entries if e.is_available(now))
        exhausted = sum(1 for e in self._entries if e.exhausted)
        cooling = len(self._entries) - active - exhausted
        return {
            "total": len(self._entries),
            "active": active,
            "cooling_down": cooling,
            "exhausted": exhausted,
        }

    def _find(self, key: str) -> KeyEntry | None:
        for entry in self._entries:
            if entry.key == key:
                return entry
        return None


class KeyPoolRegistry:
    """Holds shared KeyPool instances for all external AI/speech providers."""

    def __init__(self, settings: Settings) -> None:
        self.pools: dict[str, KeyPool] = {
            "groq": KeyPool("groq", settings.groq_api_keys),
            "gemini": KeyPool("gemini", settings.gemini_api_keys),
            "sarvam": KeyPool("sarvam", settings.sarvam_api_keys),
            "elevenlabs": KeyPool("elevenlabs", settings.elevenlabs_api_keys),
            "huggingface": KeyPool("huggingface", settings.hf_tokens),
        }

    def get(self, provider: str) -> KeyPool:
        """Return the KeyPool for a provider name."""
        return self.pools[provider]

    def status(self) -> dict[str, dict[str, int]]:
        """Return status summary across all providers."""
        return {name: pool.status() for name, pool in self.pools.items()}
