"""Async Neon Postgres pool, schema initialization, and LangGraph checkpointer setup."""

from pathlib import Path
from typing import Any

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


class DatabaseManager:
    """Manages the async psycopg connection pool and LangGraph Postgres checkpointer."""

    def __init__(self) -> None:
        self.pool: AsyncConnectionPool | None = None
        self.checkpointer: AsyncPostgresSaver | None = None

    async def connect(self, pooled_url: str, direct_url: str = "") -> None:
        """Apply schema on direct URL (if provided) and open the async connection pool."""
        if not pooled_url:
            raise ValueError("DATABASE_URL is required to connect to Neon Postgres.")

        migration_url = direct_url or pooled_url
        await apply_schema(migration_url)

        # prepare_threshold=None prevents PgBouncer duplicate prepared statement errors on Neon.
        self.pool = AsyncConnectionPool(
            conninfo=pooled_url,
            min_size=1,
            max_size=5,
            open=False,
            kwargs={
                "autocommit": True,
                "prepare_threshold": None,
                "row_factory": dict_row,
            },
        )
        await self.pool.open()

        self.checkpointer = AsyncPostgresSaver(self.pool)
        await self.checkpointer.setup()

    async def close(self) -> None:
        """Close the async connection pool cleanly."""
        if self.pool is not None:
            await self.pool.close()
            self.pool = None
            self.checkpointer = None


db_manager = DatabaseManager()


async def apply_schema(conninfo: str) -> None:
    """Execute schema.sql idempotently against Postgres."""
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    async with await psycopg.AsyncConnection.connect(
        conninfo, autocommit=True, prepare_threshold=None
    ) as conn:
        await conn.execute(sql)


async def check_db_health(pool: AsyncConnectionPool | None) -> dict[str, Any]:
    """Verify database connectivity and pgvector availability."""
    if pool is None:
        return {"connected": False, "pgvector": False, "error": "Pool not initialized"}

    try:
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute("SELECT 1 AS ok")
            await cur.fetchone()
            await cur.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') AS has_vec"
            )
            row = await cur.fetchone()
            has_vec = bool(row["has_vec"]) if row else False
        return {"connected": True, "pgvector": has_vec}
    except (psycopg.Error, OSError) as exc:
        return {"connected": False, "pgvector": False, "error": str(exc)}
