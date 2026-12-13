"""Immutable deliverables with owner transitions and single-decision guest links."""

import hashlib
import hmac
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_serializer

from backend.api.ownership import workspace_key
from backend.api.sessions import _get_memory_store, _load_session

router = APIRouter(prefix="/api", tags=["reviews"])
Format = Literal["scope", "email", "whatsapp", "note", "visit"]


class Revision(BaseModel):
    format: Format
    version: int
    body: str
    state: str
    token_hash: str | None = Field(default=None, exclude=True)
    expires_at: datetime | None = None
    decided_at: datetime | None = None
    feedback: str | None = None
    finalized_at: datetime | None = None

    @field_serializer("expires_at", "decided_at", "finalized_at")
    def utc_time(self, value: datetime | None):
        return value.astimezone(UTC) if value else None

    def status(self) -> str:
        if (
            self.state == "pending"
            and self.expires_at
            and self.expires_at <= datetime.now(UTC)
        ):
            return "expired"
        return self.state

    def public(self):
        return {**self.model_dump(), "state": self.status()}


class OwnerAction(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    format: Format
    version: int = Field(ge=0)
    state: str
    action: Literal["save", "request", "revoke", "finalize"]
    body: str | None = Field(default=None, min_length=1, max_length=30000)


class GuestAction(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    token: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: Literal["approved", "changes"] | None = None
    feedback: str | None = Field(default=None, max_length=3000)


def _token(key: str, sid: str, item: Revision) -> str:
    message = f"review:{sid}:{item.format}:{item.version}"
    return hmac.new(key.encode(), message.encode(), "sha256").hexdigest()


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _unavailable():
    return HTTPException(404, "Review unavailable. Ask the owner for a new link.")


@asynccontextmanager
async def _revisions(
    request: Request, sid: str | None = None, digest: str | None = None
):
    """Serialize updates per session. The memory fallback never awaits during mutation."""
    pool = request.app.state.repo.pool
    if pool is None:
        store = getattr(request.app.state, "reviews", None)
        if store is None:
            store = request.app.state.reviews = {}
        sessions = _get_memory_store(request)
        if sid is None:
            sid = next(
                (
                    s
                    for s, rows in store.items()
                    if s in sessions and any(r.token_hash == digest for r in rows)
                ),
                None,
            )
        if sid not in sessions:
            raise _unavailable()
        rows = store.setdefault(sid, [])
        yield rows
        sessions[sid].review_states = {r.format: r.status() for r in rows}
        return

    async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
        if sid is None:
            await cur.execute(
                "SELECT session_id FROM output_reviews WHERE token_hash=%s", (digest,)
            )
            match = await cur.fetchone()
            if not match:
                raise _unavailable()
            sid = match["session_id"]
        await cur.execute("SELECT id FROM sessions WHERE id=%s FOR UPDATE", (sid,))
        if not await cur.fetchone():
            raise _unavailable()
        await cur.execute(
            "SELECT * FROM output_reviews WHERE session_id=%s ORDER BY version", (sid,)
        )
        rows = [Revision.model_validate(row) for row in await cur.fetchall()]
        before = {(r.format, r.version): r.state for r in rows}
        yield rows
        for r in rows:
            if before.get((r.format, r.version)) == r.state:
                continue
            await cur.execute(
                """
                INSERT INTO output_reviews
                  (session_id, format, version, body, state, token_hash, expires_at,
                   decided_at, feedback, finalized_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (session_id, format, version) DO UPDATE SET
                  state=excluded.state, token_hash=excluded.token_hash,
                  expires_at=excluded.expires_at, decided_at=excluded.decided_at,
                  feedback=excluded.feedback, finalized_at=excluded.finalized_at
            """,
                (
                    sid,
                    r.format,
                    r.version,
                    r.body,
                    r.state,
                    r.token_hash,
                    r.expires_at,
                    r.decided_at,
                    r.feedback,
                    r.finalized_at,
                ),
            )
            await cur.execute(
                "UPDATE sessions SET updated_at=now() WHERE id=%s", (sid,)
            )


def _owner_view(rows: list[Revision], key: str, sid: str):
    return [
        {
            **r.public(),
            "token": _token(key, sid, r) if r.status() == "pending" else None,
        }
        for r in rows
    ]


@router.get("/sessions/{sid}/reviews")
async def history(request: Request, sid: str, key: str = Depends(workspace_key)):
    await _load_session(request, sid)
    async with _revisions(request, sid) as rows:
        return _owner_view(rows, key, sid)


@router.post("/sessions/{sid}/reviews")
async def change(
    request: Request, sid: str, data: OwnerAction, key: str = Depends(workspace_key)
):
    await _load_session(request, sid)
    async with _revisions(request, sid) as rows:
        last = next((r for r in reversed(rows) if r.format == data.format), None)
        state = last.status() if last else "draft"
        version = last.version if last else 0
        conflict = HTTPException(
            409, "This version changed. Refresh before trying again."
        )
        if data.version != version or data.state != state:
            raise conflict
        now = datetime.now(UTC)
        if data.action in ("save", "request"):
            if state == "pending":
                raise conflict
            if not data.body:
                raise HTTPException(422, "Enter the text to review.")
            if not (last and state == "draft" and data.body == last.body):
                last = Revision(
                    format=data.format,
                    version=version + 1,
                    body=data.body,
                    state="draft",
                )
                rows.append(last)
            if data.action == "request":
                last.state = "pending"
                last.expires_at = now + timedelta(days=7)
                last.token_hash = _digest(_token(key, sid, last))
        elif data.action == "revoke" and last and state == "pending":
            last.state = "revoked"
            last.token_hash = None
        elif data.action == "finalize" and last and state == "approved":
            last.state = "finalized"
            last.finalized_at = now
        else:
            raise conflict
        return _owner_view(rows, key, sid)


@router.post("/review")
async def review(request: Request, data: GuestAction):
    """Read or decide one snapshot. Tokens stay out of URLs and access logs."""
    digest = _digest(data.token)
    async with _revisions(request, digest=digest) as rows:
        item = next((r for r in rows if r.token_hash == digest), None)
        now = datetime.now(UTC)
        if not item or not item.expires_at or item.expires_at <= now:
            raise _unavailable()
        if data.decision:
            if item.state != "pending":
                raise HTTPException(409, "A decision has already been recorded.")
            if data.decision == "changes" and not data.feedback:
                raise HTTPException(422, "Describe the requested changes.")
            item.feedback = data.feedback if data.decision == "changes" else None
            item.state = data.decision
            item.decided_at = now
        return item.public()
