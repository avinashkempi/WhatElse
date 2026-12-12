"""Session lifecycle and SSE multi-agent streaming endpoints for WhatElse."""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import structlog
from fastapi import APIRouter, HTTPException, Request
from langgraph.types import Command
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from backend.agents.registry import UseCaseRegistry
from backend.db.repositories import SessionRecord, SessionRepository

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api", tags=["sessions"])


class CreateSessionRequest(BaseModel):
    """Payload for POST /api/sessions."""

    transcript: str = Field(..., min_length=1, max_length=20000)
    override_use_case: str | None = None


class UpdateSessionRequest(BaseModel):
    """Inline tap-to-edit updates for transcript or structured output."""

    transcript: str | None = None
    structured_output: dict[str, Any] | None = None


class ResumeSessionRequest(BaseModel):
    """Payload for POST /api/sessions/{id}/resume."""

    answer: str = Field(default="skip", max_length=10000)


class RefineSessionRequest(BaseModel):
    """Payload for multi-turn follow-up refinement on an existing session."""

    follow_up: str = Field(..., min_length=1, max_length=10000)


class SwitchUseCaseRequest(BaseModel):
    """Payload for POST /api/sessions/{id}/switch-use-case."""

    use_case_id: str = Field(..., min_length=1)


def _get_memory_store(request: Request) -> dict[str, SessionRecord]:
    store = getattr(request.app.state, "memory_sessions", None)
    if store is None:
        store = {}
        request.app.state.memory_sessions = store
    return store


async def _load_session(request: Request, session_id: str) -> SessionRecord:
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        rec = await repo.get_session(session_id)
    else:
        rec = _get_memory_store(request).get(session_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return rec


async def _save_session_record(
    request: Request,
    session_id: str,
    **fields: Any,
) -> SessionRecord:
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        updated = await repo.update_session(session_id, **fields)
        if updated is not None:
            return updated
    store = _get_memory_store(request)
    existing = store[session_id]
    data = existing.model_dump()
    for k, v in fields.items():
        if v is not None:
            data[k] = v
    updated = SessionRecord.model_validate(data)
    store[session_id] = updated
    return updated


async def _update_thread_id(request: Request, session_id: str, new_thread_id: str) -> None:
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        async with repo.pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "UPDATE sessions SET thread_id = %s, updated_at = now() WHERE id = %s",
                (new_thread_id, session_id),
            )
    else:
        _get_memory_store(request)[session_id].thread_id = new_thread_id


def _extract_node_updates(chunk: Any) -> list[tuple[str, dict[str, Any]]]:
    """Normalize LangGraph stream_mode='updates' (with subgraphs=True) chunks."""
    if isinstance(chunk, tuple) and len(chunk) == 2:
        _, payload = chunk
    else:
        payload = chunk
    if not isinstance(payload, dict):
        return []
    return [(node_name, node_out) for node_name, node_out in payload.items()]


def _sse_event(event: str, data: dict[str, Any]) -> dict[str, str]:
    return {"event": event, "data": json.dumps(data, default=str)}


async def _stream_graph_execution(
    request: Request,
    session: SessionRecord,
    graph_input: Any,
    *,
    thread_id: str,
    follow_ups: list[str] | None = None,
) -> Any:
    """Async generator yielding SSE events from a LangGraph orchestrator run."""
    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    latest_route = session.use_case_id
    latest_conf = session.confidence
    latest_score = session.completeness_score
    latest_gaps = session.missing_gaps
    latest_output = dict(session.structured_output or {})
    existing_follow_ups = list(follow_ups if follow_ups is not None else latest_output.get("_follow_ups", []))
    collected_trace: list[dict[str, Any]] = []
    seen_event_ids: set[str] = set()
    interrupted_payload: dict[str, Any] | None = None

    try:
        async for chunk in graph.astream(
            graph_input,
            config=config,
            stream_mode="updates",
            subgraphs=True,
        ):
            for node_name, node_out in _extract_node_updates(chunk):
                if node_name == "__interrupt__":
                    raw_intr = (
                        node_out[0]
                        if isinstance(node_out, (list, tuple)) and node_out
                        else node_out
                    )
                    val = getattr(raw_intr, "value", raw_intr)
                    if isinstance(val, dict):
                        interrupted_payload = val
                        latest_score = int(val.get("completeness_score", latest_score))
                        latest_gaps = list(val.get("gaps", latest_gaps))
                    continue

                if not isinstance(node_out, dict):
                    continue

                if "route_use_case" in node_out:
                    latest_route = str(node_out["route_use_case"])
                    latest_conf = float(node_out.get("route_confidence", latest_conf))
                    yield _sse_event(
                        "route",
                        {
                            "use_case_id": latest_route,
                            "confidence": latest_conf,
                            "reasoning": node_out.get("route_reasoning", ""),
                        },
                    )

                for evt in node_out.get("agent_events") or []:
                    eid = evt.get("event_id")
                    if eid and eid in seen_event_ids:
                        continue
                    if eid:
                        seen_event_ids.add(eid)
                    collected_trace.append(evt)
                    yield _sse_event("agent_step", evt)

                if "completeness_score" in node_out:
                    latest_score = int(node_out["completeness_score"])
                if "missing_gaps" in node_out:
                    latest_gaps = list(node_out["missing_gaps"])
                if node_out.get("follow_up_answers"):
                    existing_follow_ups = list(node_out["follow_up_answers"])
                if node_out.get("structured_output"):
                    latest_output = dict(node_out["structured_output"])

        latest_output["_agent_trace"] = collected_trace
        latest_output["_follow_ups"] = existing_follow_ups

        if interrupted_payload is not None:
            saved = await _save_session_record(
                request,
                session.id,
                use_case_id=latest_route,
                confidence=latest_conf,
                completeness_score=latest_score,
                missing_gaps=latest_gaps,
                structured_output=latest_output,
                status="awaiting_input",
            )
            yield _sse_event(
                "interrupt",
                {
                    "session": saved.model_dump(mode="json"),
                    "interrupt": interrupted_payload,
                },
            )
            return

        saved = await _save_session_record(
            request,
            session.id,
            use_case_id=latest_route,
            confidence=latest_conf,
            completeness_score=latest_score,
            missing_gaps=latest_gaps,
            structured_output=latest_output,
            status="completed",
        )
        yield _sse_event("complete", {"session": saved.model_dump(mode="json")})
    except Exception as exc:  # surface structured SSE error instead of hanging stream
        logger.exception("agent_stream_failed", session_id=session.id, error=str(exc))
        yield _sse_event("error", {"detail": str(exc)})


@router.get("/use-cases")
async def list_use_cases(request: Request) -> dict[str, Any]:
    """Return all registered use-case metadata for routing and UI switching."""
    registry: UseCaseRegistry = request.app.state.registry
    return {"use_cases": registry.list_metadata()}


@router.get("/sessions")
async def list_sessions(request: Request, limit: int = 20) -> dict[str, Any]:
    """List recent sessions."""
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        sessions = await repo.list_sessions(limit=limit)
    else:
        sessions = list(_get_memory_store(request).values())[-limit:][::-1]
    return {"sessions": [s.model_dump(mode="json") for s in sessions]}


@router.post("/sessions")
async def create_session(request: Request, payload: CreateSessionRequest) -> dict[str, Any]:
    """Create a new voice/text session."""
    repo: SessionRepository = request.app.state.repo
    initial_uc = payload.override_use_case or "generic"
    rec = await repo.create_session(
        transcript=payload.transcript.strip(),
        use_case_id=initial_uc,
    )
    if repo.pool is None:
        _get_memory_store(request)[rec.id] = rec
    return {"session": rec.model_dump(mode="json")}


@router.get("/sessions/{session_id}")
async def get_session(request: Request, session_id: str) -> dict[str, Any]:
    """Fetch a single session by ID."""
    rec = await _load_session(request, session_id)
    return {"session": rec.model_dump(mode="json")}


@router.patch("/sessions/{session_id}")
async def update_session(
    request: Request,
    session_id: str,
    payload: UpdateSessionRequest,
) -> dict[str, Any]:
    """Save inline user edits to transcript or structured output."""
    await _load_session(request, session_id)
    updated = await _save_session_record(
        request,
        session_id,
        transcript=payload.transcript,
        structured_output=payload.structured_output,
    )
    return {"session": updated.model_dump(mode="json")}


@router.delete("/sessions/{session_id}")
async def delete_session(request: Request, session_id: str) -> dict[str, bool]:
    """Delete a session."""
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        deleted = await repo.delete_session(session_id)
    else:
        deleted = _get_memory_store(request).pop(session_id, None) is not None
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found.")
    return {"deleted": True}


@router.post("/sessions/{session_id}/stream")
async def stream_session(
    request: Request,
    session_id: str,
    override_use_case: str | None = None,
) -> EventSourceResponse:
    """Run the Orchestrator + selected subgraph and stream SSE progress events."""
    session = await _load_session(request, session_id)
    graph_input: dict[str, Any] = {
        "session_id": session.id,
        "thread_id": session.thread_id,
        "transcript": session.transcript,
    }
    if override_use_case:
        graph_input["override_use_case"] = override_use_case

    return EventSourceResponse(
        _stream_graph_execution(request, session, graph_input, thread_id=session.thread_id)
    )


@router.post("/sessions/{session_id}/resume")
async def resume_session(
    request: Request,
    session_id: str,
    payload: ResumeSessionRequest,
) -> EventSourceResponse:
    """Resume an interrupted LangGraph session with the user's clarification answer."""
    session = await _load_session(request, session_id)
    return EventSourceResponse(
        _stream_graph_execution(
            request,
            session,
            Command(resume={"answer": payload.answer}),
            thread_id=session.thread_id,
        )
    )


@router.post("/sessions/{session_id}/refine")
async def refine_session(
    request: Request,
    session_id: str,
    payload: RefineSessionRequest,
) -> EventSourceResponse:
    """Continue a session with a multi-turn voice/text follow-up using stored memory."""
    session = await _load_session(request, session_id)
    new_thread_id = f"thread-{session.id}-{uuid4().hex[:6]}"
    await _update_thread_id(request, session.id, new_thread_id)
    session = await _load_session(request, session_id)

    prior_follow_ups = list((session.structured_output or {}).get("_follow_ups") or [])
    updated_follow_ups = [*prior_follow_ups, payload.follow_up.strip()]

    graph_input: dict[str, Any] = {
        "session_id": session.id,
        "thread_id": new_thread_id,
        "transcript": session.transcript,
        "follow_up_answers": updated_follow_ups,
        "active_use_case": session.use_case_id,
        "is_refine": True,
        "prior_output": session.structured_output or {},
    }
    return EventSourceResponse(
        _stream_graph_execution(
            request,
            session,
            graph_input,
            thread_id=new_thread_id,
            follow_ups=updated_follow_ups,
        )
    )


@router.post("/sessions/{session_id}/switch-use-case")
async def switch_use_case(
    request: Request,
    session_id: str,
    payload: SwitchUseCaseRequest,
) -> EventSourceResponse:
    """Override a misrouted use case and re-run on a fresh thread checkpoint."""
    registry: UseCaseRegistry = request.app.state.registry
    if not registry.has(payload.use_case_id):
        raise HTTPException(
            status_code=400,
            detail=f"Unknown use_case_id: {payload.use_case_id}",
        )
    session = await _load_session(request, session_id)
    new_thread_id = f"thread-{session.id}-{uuid4().hex[:6]}"
    await _update_thread_id(request, session.id, new_thread_id)
    session = await _load_session(request, session_id)

    prior_follow_ups = list((session.structured_output or {}).get("_follow_ups") or [])
    graph_input = {
        "session_id": session.id,
        "thread_id": new_thread_id,
        "transcript": session.transcript,
        "follow_up_answers": prior_follow_ups,
        "override_use_case": payload.use_case_id,
    }
    return EventSourceResponse(
        _stream_graph_execution(
            request,
            session,
            graph_input,
            thread_id=new_thread_id,
            follow_ups=prior_follow_ups,
        )
    )
