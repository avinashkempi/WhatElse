"""Async Postgres repositories for sessions and pgvector knowledge chunks."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any, LiteralString
from uuid import uuid4

from psycopg import sql
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, Field


class SessionRecord(BaseModel):
    """Persisted voice-first WhatElse session."""

    id: str
    thread_id: str
    owner_hash: str | None = Field(default=None, exclude=True)
    review_states: dict[str, str] = Field(default_factory=dict)
    use_case_id: str = "generic"
    confidence: float = 0.0
    transcript: str = ""
    language_context: dict[str, Any] = Field(default_factory=dict)
    structured_output: dict[str, Any] = Field(default_factory=dict)
    missing_gaps: list[dict[str, Any]] = Field(default_factory=list)
    completeness_score: int = 0
    status: str = "active"
    created_at: datetime | None = None
    updated_at: datetime | None = None


def format_pgvector(embedding: list[float]) -> str:
    """Serialize a float list into pgvector text literal '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{val:.6f}" for val in embedding) + "]"


class SessionRepository:
    """CRUD and vector similarity operations backed by Neon Postgres."""

    def __init__(self, pool: AsyncConnectionPool | None) -> None:
        self.pool = pool

    async def create_session(
        self,
        *,
        language_context: dict[str, Any] | None = None,
        transcript: str = "",
        use_case_id: str = "generic",
        owner_hash: str | None = None,
        session_id: str | None = None,
        thread_id: str | None = None,
    ) -> SessionRecord:
        """Insert a new session row and return the created SessionRecord."""
        sid = session_id or uuid4().hex[:12]
        tid = thread_id or f"thread-{sid}"

        if self.pool is None:
            return SessionRecord(
                id=sid,
                owner_hash=owner_hash,
                thread_id=tid,
                use_case_id=use_case_id,
                transcript=transcript,
                language_context=language_context or {},
            )

        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO sessions (id, thread_id, use_case_id, transcript, status, owner_hash, language_context)
                VALUES (%s, %s, %s, %s, 'active', %s, %s::jsonb)
                RETURNING id, thread_id, owner_hash, use_case_id, confidence, transcript, language_context,
                          structured_output, missing_gaps, completeness_score,
                          status, created_at, updated_at
                """,
                (sid, tid, use_case_id, transcript, owner_hash, json.dumps(language_context or {})),
            )
            row = await cur.fetchone()
        return SessionRecord.model_validate(row)

    async def get_session(self, session_id: str) -> SessionRecord | None:
        """Fetch a single session by ID, or None if missing."""
        if self.pool is None:
            return None

        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, thread_id, owner_hash, use_case_id, confidence, transcript, language_context,
                       structured_output, missing_gaps, completeness_score,
                       status, created_at, updated_at
                FROM sessions
                WHERE id = %s
                """,
                (session_id,),
            )
            row = await cur.fetchone()
        return SessionRecord.model_validate(row) if row else None

    async def list_sessions(self, owner_hash: str, limit: int = 20) -> list[SessionRecord]:
        """Return recent sessions ordered newest-first."""
        if self.pool is None:
            return []

        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, thread_id, owner_hash, use_case_id, confidence, transcript, language_context,
                       structured_output, missing_gaps, completeness_score,
                       status, created_at, updated_at,
                       COALESCE((
                           SELECT jsonb_object_agg(format, current_state) FROM (
                               SELECT DISTINCT ON (format) format,
                                 CASE WHEN state='pending' AND expires_at <= now()
                                      THEN 'expired' ELSE state END AS current_state
                               FROM output_reviews WHERE session_id=sessions.id
                               ORDER BY format, version DESC
                           ) latest
                       ), '{}'::jsonb) AS review_states
                FROM sessions WHERE owner_hash = %s
                ORDER BY updated_at DESC
                LIMIT %s
                """,
                (owner_hash, limit),
            )
            rows = await cur.fetchall()
        return [SessionRecord.model_validate(r) for r in rows]

    async def update_session(
        self,
        session_id: str,
        *,
        expected_updated_at: datetime | None = None,
        thread_id: str | None = None,
        use_case_id: str | None = None,
        confidence: float | None = None,
        transcript: str | None = None,
        language_context: dict[str, Any] | None = None,
        structured_output: dict[str, Any] | None = None,
        missing_gaps: list[dict[str, Any]] | None = None,
        completeness_score: int | None = None,
        status: str | None = None,
    ) -> SessionRecord | None:
        """Update mutable session fields and refresh updated_at."""
        if self.pool is None:
            return None

        updates: list[LiteralString] = ["updated_at = now()"]
        params: list[Any] = []

        if thread_id is not None:
            updates.append("thread_id = %s")
            params.append(thread_id)
        if use_case_id is not None:
            updates.append("use_case_id = %s")
            params.append(use_case_id)
        if confidence is not None:
            updates.append("confidence = %s")
            params.append(confidence)
        if transcript is not None:
            updates.append("transcript = %s")
            params.append(transcript)
        if language_context is not None:
            updates.append("language_context = %s::jsonb")
            params.append(json.dumps(language_context))
        if structured_output is not None:
            updates.append("structured_output = %s::jsonb")
            params.append(json.dumps(structured_output))
        if missing_gaps is not None:
            updates.append("missing_gaps = %s::jsonb")
            params.append(json.dumps(missing_gaps))
        if completeness_score is not None:
            updates.append("completeness_score = %s")
            params.append(completeness_score)
        if status is not None:
            updates.append("status = %s")
            params.append(status)

        params.append(session_id)
        guard = ""
        if expected_updated_at is not None:
            guard = " AND updated_at = %s"
            params.append(expected_updated_at)
        query = sql.SQL("""
            UPDATE sessions
            SET {}
            WHERE id = %s{}
            RETURNING id, thread_id, owner_hash, use_case_id, confidence, transcript, language_context,
                      structured_output, missing_gaps, completeness_score,
                      status, created_at, updated_at
        """).format(sql.SQL(", ").join(map(sql.SQL, updates)), sql.SQL(guard))
        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(query, params)
            row = await cur.fetchone()
        return SessionRecord.model_validate(row) if row else None

    async def delete_session(self, session_id: str) -> bool:
        """Delete a session and cascade its knowledge_chunks."""
        if self.pool is None:
            return False

        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute("DELETE FROM sessions WHERE id = %s", (session_id,))
            return cur.rowcount > 0

    async def upsert_knowledge_chunk(
        self,
        *,
        session_id: str,
        use_case_id: str,
        content: str,
        embedding: list[float],
    ) -> str:
        """Store or replace a 384-dim knowledge chunk for a session."""
        chunk_id = f"chunk-{session_id}"
        if self.pool is None:
            return chunk_id

        vec_literal = format_pgvector(embedding)
        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO knowledge_chunks (id, session_id, use_case_id, content, embedding)
                VALUES (%s, %s, %s, %s, %s::vector)
                ON CONFLICT (id) DO UPDATE SET
                    use_case_id = EXCLUDED.use_case_id,
                    content = EXCLUDED.content,
                    embedding = EXCLUDED.embedding
                """,
                (chunk_id, session_id, use_case_id, content, vec_literal),
            )
        return chunk_id

    async def search_similar_chunks(
        self,
        *,
        use_case_id: str,
        query_embedding: list[float],
        exclude_session_id: str | None = None,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Retrieve top similar past chunks via pgvector cosine distance."""
        if self.pool is None or not query_embedding:
            return []

        vec_literal = format_pgvector(query_embedding)
        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id, session_id, use_case_id, content,
                       1 - (embedding <=> %s::vector) AS similarity
                FROM knowledge_chunks
                WHERE use_case_id = %s
                  AND session_id <> %s
                  AND session_id IN (SELECT id FROM sessions WHERE owner_hash =
                      (SELECT owner_hash FROM sessions WHERE id = %s))
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (
                    vec_literal,
                    use_case_id,
                    exclude_session_id,
                    exclude_session_id,
                    vec_literal,
                    limit,
                ),
            )
            rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def get_cached_response(self, cache_key: str) -> dict[str, Any] | None:
        """Fetch an unexpired exact-match cached response and increment hit_count."""
        if self.pool is None or not cache_key:
            return None

        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE response_cache
                SET hit_count = hit_count + 1
                WHERE cache_key = %s
                  AND (expires_at IS NULL OR expires_at > now())
                RETURNING payload, hit_count, use_case_id, prompt_version, model_id
                """,
                (cache_key,),
            )
            row = await cur.fetchone()
        return dict(row) if row else None

    async def set_cached_response(
        self,
        *,
        cache_key: str,
        use_case_id: str,
        prompt_version: str,
        model_id: str,
        payload: dict[str, Any],
        ttl_seconds: int | None = None,
    ) -> None:
        """Insert or update a cached response payload in Postgres."""
        if self.pool is None or not cache_key:
            return

        expires_at = (
            datetime.now(UTC) + timedelta(seconds=ttl_seconds)
            if ttl_seconds and ttl_seconds > 0
            else None
        )
        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO response_cache (
                    cache_key, use_case_id, prompt_version, model_id, payload, hit_count, expires_at
                )
                VALUES (%s, %s, %s, %s, %s::jsonb, 0, %s)
                ON CONFLICT (cache_key) DO UPDATE SET
                    use_case_id = EXCLUDED.use_case_id,
                    prompt_version = EXCLUDED.prompt_version,
                    model_id = EXCLUDED.model_id,
                    payload = EXCLUDED.payload,
                    created_at = now(),
                    expires_at = EXCLUDED.expires_at
                """,
                (
                    cache_key,
                    use_case_id,
                    prompt_version,
                    model_id,
                    json.dumps(payload, default=str),
                    expires_at,
                ),
            )

    async def purge_expired_cache(self) -> int:
        """Delete expired rows from response_cache and return deleted row count."""
        if self.pool is None:
            return 0
        async with self.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "DELETE FROM response_cache WHERE expires_at IS NOT NULL AND expires_at <= now()"
            )
            return cur.rowcount
