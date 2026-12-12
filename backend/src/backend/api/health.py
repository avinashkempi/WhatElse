"""Health check endpoint reporting Neon Postgres, pgvector, and live KeyPool health."""

from fastapi import APIRouter, Request

from backend.config import get_settings
from backend.db.database import check_db_health, db_manager

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health_check(request: Request) -> dict:
    """Return service health, Neon database status, and live provider pool status."""
    settings = get_settings()
    db_status = await check_db_health(db_manager.pool)
    status = "ok" if db_status.get("connected") else "degraded"

    provider_router = getattr(request.app.state, "router", None)
    pool_status = (
        provider_router.pools.status()
        if provider_router is not None
        else settings.provider_key_counts()
    )
    response_cache = getattr(request.app.state, "response_cache", None)
    cache_stats = (
        response_cache.stats.to_dict()
        if response_cache is not None
        else {"demo_hits": 0, "response_hits": 0, "misses": 0, "tokens_saved": 0}
    )

    return {
        "status": status,
        "app": settings.app_name,
        "database": db_status,
        "providers": pool_status,
        "cache": cache_stats,
        "default_tts_provider": settings.default_tts_provider,
        "observability_provider": getattr(
            request.app.state, "active_observability", settings.observability_provider
        ),
    }
