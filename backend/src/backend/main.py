"""FastAPI application entrypoint for WhatElse."""

from contextlib import asynccontextmanager

import httpx
import psycopg
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.memory import MemorySaver

from backend.agents.orchestrator import build_orchestrator_graph
from backend.agents.registry import build_default_registry
from backend.api.health import router as health_router
from backend.api.reviews import router as reviews_router
from backend.api.sessions import router as sessions_router
from backend.api.speech import router as speech_router
from backend.config import get_settings
from backend.core.cache import DemoFixtureCache, ResponseCache
from backend.core.key_pool import KeyPoolRegistry
from backend.core.observability import configure_logging, configure_observability
from backend.core.providers import ProviderRouter
from backend.db.database import db_manager
from backend.db.repositories import SessionRepository

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage DB pool, HTTP client, KeyPoolRegistry, and LangGraph orchestrator lifecycle."""
    configure_logging()
    settings = get_settings()
    app.state.active_observability = configure_observability(settings)

    http_client = httpx.AsyncClient(timeout=45.0)
    app.state.http_client = http_client
    app.state.router = ProviderRouter(
        settings=settings,
        pool_registry=KeyPoolRegistry(settings),
        http_client=http_client,
    )

    if settings.database_url:
        try:
            await db_manager.connect(
                pooled_url=settings.database_url,
                direct_url=settings.effective_direct_database_url,
            )
            logger.info("neon_db_connected")
        except (psycopg.Error, OSError, ValueError) as exc:
            logger.warning("neon_db_connect_failed", error=str(exc))
    else:
        logger.warning("neon_db_skipped", reason="DATABASE_URL not configured")

    app.state.active_sessions = set()
    app.state.registry = build_default_registry()
    # Quick briefs persist one final snapshot. No per-node Postgres checkpoints.
    app.state.brief_graph = build_orchestrator_graph(app.state.router, registry=app.state.registry)
    app.state.repo = SessionRepository(db_manager.pool)
    app.state.demo_cache = DemoFixtureCache()
    app.state.response_cache = ResponseCache(
        app.state.repo,
        demo_cache=app.state.demo_cache,
        ttl_seconds=settings.response_cache_ttl_seconds,
    )
    app.state.checkpointer = db_manager.checkpointer or MemorySaver()
    app.state.graph = build_orchestrator_graph(
        app.state.router,
        registry=app.state.registry,
        repo=app.state.repo,
        checkpointer=app.state.checkpointer,
    )

    yield

    await http_client.aclose()
    await db_manager.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="WhatElse API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(reviews_router)
    app.include_router(speech_router)
    app.include_router(sessions_router)
    return app


app = create_app()
