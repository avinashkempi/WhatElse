"""Session lifecycle and SSE multi-agent streaming endpoints for WhatElse."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from langgraph.types import Command
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from backend.agents.brief import document, localized_summary, question_for
from backend.agents.registry import UseCaseRegistry
from backend.agents.use_cases.real_estate import construction
from backend.api.ownership import workspace_key
from backend.config import get_settings
from backend.core.cache import DemoFixtureCache, ResponseCache, build_cache_key
from backend.db.repositories import SessionRecord, SessionRepository
from backend.languages import WORKSPACE_LANGUAGES, Preferences

logger = structlog.get_logger(__name__)

async def session_run(request: Request) -> AsyncIterator[None]:
    """Hold the slot until streaming ends, including client disconnects."""
    sid = request.path_params.get("session_id")
    if not sid or request.method == "GET":
        yield
        return
    slots = request.app.state.active_sessions
    if sid in slots:
        raise HTTPException(409, "This brief is already being updated.")
    slots.add(sid)
    try:
        yield
    finally:
        slots.discard(sid)


router = APIRouter(prefix="/api", tags=["sessions"], dependencies=[Depends(workspace_key), Depends(session_run)])


class CreateSessionRequest(Preferences):
    """Payload for POST /api/sessions."""

    compact: bool = False
    transcript: str = Field(..., min_length=1, max_length=20000)
    override_use_case: str | None = None


class UpdateSessionRequest(BaseModel):
    """Inline tap-to-edit updates for transcript or structured output."""

    transcript: str | None = None
    structured_output: dict[str, Any] | None = None


class GapAnswerItem(BaseModel):
    """Single answered missing-detail item in a consolidated review submission."""

    field: str = Field(..., min_length=1, max_length=200)
    question: str = Field(default="", max_length=1000)
    answer: str = Field(..., min_length=1, max_length=5000)


class ResumeSessionRequest(BaseModel):
    """Payload for POST /api/sessions/{id}/resume."""

    answer: str = Field(default="skip", max_length=10000)
    answers: list[GapAnswerItem] = Field(default_factory=list)


class RefineSessionRequest(BaseModel):
    """Payload for multi-turn follow-up refinement on an existing session."""

    follow_up: str = Field(default="", max_length=10000)
    answers: list[GapAnswerItem] = Field(default_factory=list)


def _consolidate_answers(
    single_text: str,
    items: list[GapAnswerItem],
    *,
    default_if_empty: str = "",
) -> str:
    """Combine per-gap answers and an optional general note into one consolidated update."""
    parts: list[str] = []
    for item in items:
        ans = item.answer.strip()
        if ans:
            parts.append(f"{item.field.strip()}: {ans}")
    cleaned_single = single_text.strip()
    if cleaned_single and not (items and cleaned_single.lower() == "skip"):
        parts.append(cleaned_single)
    if not parts:
        return default_if_empty
    return "\n".join(parts)


_PUBLIC_STAGE_MAP: dict[str, tuple[str, str]] = {
    "orchestrator": ("route", "Understanding your note"),
    "freelancer_extractor": ("extract", "Capturing project details"),
    "real_estate_extractor": ("extract", "Capturing property details"),
    "generic_fact_extractor": ("extract", "Organizing key facts"),
    "freelancer_gap_auditor": ("audit", "Checking for missing details"),
    "real_estate_auditor": ("audit", "Checking legal & cost details"),
    "generic_gap_finder": ("audit", "Finding missing details"),
    "clarify_gate": ("clarify", "Clarification check"),
    "freelancer_strategist": ("draft", "Preparing summary & drafts"),
    "real_estate_strategist": ("draft", "Preparing verdict & drafts"),
}


def _sanitize_public_trace_event(evt: dict[str, Any]) -> dict[str, Any]:
    """Strip internal LLM/tool/timing telemetry and return a public-safe milestone."""
    agent_id = str(evt.get("agent") or "")
    raw_label = str(evt.get("label") or "")
    stage, default_title = _PUBLIC_STAGE_MAP.get(agent_id, ("progress", raw_label or "Processing"))

    title = default_title
    if agent_id == "clarify_gate":
        if "Without Extra" in raw_label:
            title = "Continuing with available details"
        elif "Received" in raw_label:
            title = "Added your clarifications"
    elif agent_id == "orchestrator" and evt.get("manual_override"):
        title = "Switched focus area"

    highlights: list[str] = []
    deliverables_count = evt.get("deliverables_count")
    if isinstance(deliverables_count, int) and deliverables_count > 0:
        highlights.append(
            f"{deliverables_count} deliverable{'s' if deliverables_count != 1 else ''} noted"
        )
    category = evt.get("category")
    if isinstance(category, str) and category.strip():
        highlights.append(category.strip())
    gaps_found = evt.get("gaps_found")
    if isinstance(gaps_found, int):
        if gaps_found == 0:
            highlights.append("All key details covered")
        else:
            highlights.append(
                f"{gaps_found} detail{'s' if gaps_found != 1 else ''} to confirm"
            )
    past_matches = evt.get("past_matches")
    if isinstance(past_matches, int) and past_matches > 0:
        highlights.append("Compared with past notes")

    summary = ""
    raw_summary = str(evt.get("summary") or "").strip()
    if stage == "route":
        summary = "Matched your note to the most helpful structure."
    elif stage == "audit":
        if isinstance(gaps_found, int) and gaps_found > 0:
            summary = "Reviewed what you shared and highlighted a few missing pieces."
        else:
            summary = "Reviewed what you shared — everything looks well covered."
    elif stage == "draft":
        summary = "Your structured overview and follow-up messages are ready."
    elif stage == "clarify":
        summary = raw_summary if "Received" in raw_label else "Moving forward to prepare your brief."
    elif raw_summary:
        summary = raw_summary

    public_evt: dict[str, Any] = {
        "event_id": evt.get("event_id"),
        "stage": stage,
        "title": title,
    }
    if summary:
        public_evt["summary"] = summary
    if highlights:
        public_evt["highlights"] = highlights
    return public_evt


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
    if rec is None or rec.owner_hash != request.state.owner:
        raise HTTPException(status_code=404, detail="Session not found.")
    request.state.session_version = rec.updated_at
    return rec


async def _save_session_record(
    request: Request,
    session_id: str,
    **fields: Any,
) -> SessionRecord:
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        updated = await repo.update_session(session_id, expected_updated_at=request.state.session_version, **fields)
        if updated is None:
            raise HTTPException(409, "This session changed. Reopen it before trying again.")
        return updated
    store = _get_memory_store(request)
    existing = store[session_id]
    data = existing.model_dump()
    data["owner_hash"] = existing.owner_hash
    for k, v in fields.items():
        if v is not None:
            data[k] = v
    data["updated_at"] = datetime.now(UTC)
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


def _get_response_cache(request: Request) -> ResponseCache:
    cache = getattr(request.app.state, "response_cache", None)
    if cache is None:
        settings = get_settings()
        demo_cache = getattr(request.app.state, "demo_cache", None) or DemoFixtureCache()
        cache = ResponseCache(
            getattr(request.app.state, "repo", None),
            demo_cache=demo_cache,
            ttl_seconds=settings.response_cache_ttl_seconds,
        )
        request.app.state.demo_cache = demo_cache
        request.app.state.response_cache = cache
    return cache


def _extract_node_updates(chunk: object) -> list[tuple[str, object]]:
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


async def _stream_cached_snapshot(
    request: Request,
    session: SessionRecord,
    snapshot: dict[str, Any],
    *,
    cache_source: str,
    step_delay_ms: int = 0,
) -> AsyncIterator[dict[str, str]]:
    """Replay a cached demo or exact-match response over SSE with zero LLM calls."""
    try:
        use_case_id = str(snapshot.get("use_case_id") or session.use_case_id or "generic")
        confidence = float(snapshot.get("confidence") or 1.0)
        completeness_score = int(snapshot.get("completeness_score") or 0)
        missing_gaps = list(snapshot.get("missing_gaps") or [])
        agent_steps = list(snapshot.get("agent_steps") or [])
        structured_output = dict(snapshot.get("structured_output") or {})

        yield _sse_event("route", {"use_case_id": use_case_id})
        for step in agent_steps:
            if step_delay_ms > 0:
                await asyncio.sleep(step_delay_ms / 1000.0)
            yield _sse_event("agent_step", step)

        structured_output["_agent_trace"] = agent_steps
        structured_output.setdefault("_follow_ups", [])
        structured_output["_cache_hit"] = cache_source

        saved = await _save_session_record(
            request,
            session.id,
            use_case_id=use_case_id,
            confidence=confidence,
            completeness_score=completeness_score,
            missing_gaps=missing_gaps,
            structured_output=structured_output,
            status="completed",
        )
        logger.info(
            "session_cache_replayed",
            session_id=session.id,
            use_case_id=use_case_id,
            cache_source=cache_source,
            tokens_saved=int(snapshot.get("tokens_used") or 0),
        )
        yield _sse_event("complete", {"session": saved.model_dump(mode="json")})
    except TimeoutError:
        yield _sse_event("error", {"detail":"Analysis timed out. Your saved note is available to retry."})
    except HTTPException as exc:
        yield _sse_event("error", {"detail":exc.detail})
    except Exception as exc:  # surface structured SSE error instead of hanging stream
        logger.exception("cached_stream_failed", session_id=session.id, error=str(exc))
        yield _sse_event("error", {"detail": str(exc)})


def _close_questions(output: dict[str, Any]) -> None:
    """Keep output.gaps as the coverage audit, separate from actionable questions."""
    output["_clarification_complete"] = True
    output["prioritized_questions"] = []


async def _stream_graph_execution(
    request: Request,
    session: SessionRecord,
    graph_input: Any,
    *,
    thread_id: str,
    follow_ups: list[str] | None = None,
    response_cache: ResponseCache | None = None,
    cache_key: str | None = None,
) -> AsyncIterator[dict[str, str]]:
    """Async generator yielding SSE events from a LangGraph orchestrator run."""
    compact = session.language_context.get("compact", False)
    graph = request.app.state.brief_graph if compact else request.app.state.graph
    started = time.monotonic()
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
    total_tokens_used = 0
    cached_tokens_used = 0

    async def updates():
        async for chunk in graph.astream(
            graph_input,
            config=config,
            stream_mode="updates",
            subgraphs=True,
        ):
            yield chunk

    try:
        iterator = updates()
        deadline = started + (40 if compact else 100)
        while True:
            try:
                async with asyncio.timeout(max(0, deadline - time.monotonic())):
                    chunk = await anext(iterator)
            except StopAsyncIteration:
                break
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
                        {"use_case_id": latest_route},
                    )

                for evt in node_out.get("agent_events") or []:
                    eid = evt.get("event_id")
                    if eid and eid in seen_event_ids:
                        continue
                    if eid:
                        seen_event_ids.add(eid)
                    total_tokens_used += int(evt.get("total_tokens") or 0)
                    cached_tokens_used += int(evt.get("cached_tokens") or 0)
                    public_evt = _sanitize_public_trace_event(evt)
                    collected_trace.append(public_evt)
                    yield _sse_event("agent_step", public_evt)

                if compact and "structured_output" in node_out:
                    rendered = node_out["structured_output"]
                    if not rendered.get("_translation_pending"):
                        yield _sse_event("preview", {"summary": rendered["summary"]})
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
        latest_output["_follow_up_languages"] = [
            session.language_context.get("conversation_language", "en-IN")
        ] * len(existing_follow_ups)
        latest_output.pop("_cache_hit", None)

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
            logger.info(
                "session_token_usage",
                session_id=session.id,
                use_case_id=latest_route,
                status="awaiting_input",
                total_tokens=total_tokens_used,
                cached_tokens=cached_tokens_used,
            )
            yield _sse_event(
                "interrupt",
                {
                    "session": saved.model_dump(mode="json"),
                    "interrupt": interrupted_payload,
                },
            )
            return

        if existing_follow_ups or isinstance(graph_input, Command):
            _close_questions(latest_output)
            latest_gaps = []

        saved = await _save_session_record(
            request,
            session.id,
            thread_id=thread_id,
            use_case_id=latest_route,
            confidence=latest_conf,
            completeness_score=latest_score,
            missing_gaps=latest_gaps,
            structured_output=latest_output,
            status="completed",
        )
        logger.info(
            "session_token_usage",
            session_id=session.id,
            use_case_id=latest_route,
            status="completed",
            duration_ms=round((time.monotonic()-started)*1000),
            total_tokens=total_tokens_used,
            cached_tokens=cached_tokens_used,
        )
        if response_cache is not None and cache_key and not latest_output.get("_translation_pending"):
            settings = get_settings()
            cached_output = dict(latest_output)
            cached_output.pop("_agent_trace", None)
            cached_output.pop("_follow_ups", None)
            cached_output.pop("_follow_up_languages", None)
            await response_cache.set(
                cache_key=cache_key,
                use_case_id=latest_route,
                prompt_version=settings.cache_prompt_version,
                model_id=f"{settings.groq_fast_model}|{settings.groq_reasoning_model}",
                payload={
                    "use_case_id": latest_route,
                    "confidence": latest_conf,
                    "completeness_score": latest_score,
                    "missing_gaps": latest_gaps,
                    "agent_steps": collected_trace,
                    "structured_output": cached_output,
                    "tokens_used": total_tokens_used,
                },
            )
        yield _sse_event("complete", {"session": saved.model_dump(mode="json")})
    except TimeoutError:
        yield _sse_event("error", {"detail":"Analysis timed out. Your saved note is available to retry."})
    except HTTPException as exc:
        yield _sse_event("error", {"detail":exc.detail})
    except Exception as exc:  # surface structured SSE error instead of hanging stream
        logger.exception("agent_stream_failed", session_id=session.id, kind=type(exc).__name__)
        yield _sse_event("error", {"detail": "Could not process this update. Check the note and retry."})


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
        sessions = await repo.list_sessions(request.state.owner, limit=limit)
    else:
        sessions = [
            s for s in _get_memory_store(request).values()
            if s.owner_hash == request.state.owner
        ][-limit:][::-1]
        reviews = getattr(request.app.state, "reviews", {})
        for session in sessions:
            session.review_states = {
                r.format: r.status() for r in reviews.get(session.id, [])
            }
    return {"sessions": [s.model_dump(mode="json") for s in sessions]}


@router.post("/sessions")
async def create_session(request: Request, payload: CreateSessionRequest) -> dict[str, Any]:
    """Create a new voice/text session."""
    repo: SessionRepository = request.app.state.repo
    initial_uc = payload.override_use_case or "generic"
    if not payload.transcript.strip():
        raise HTTPException(422, "Transcript is empty")
    context = payload.resolve(payload.transcript)
    context["compact"] = (payload.compact or construction.matches(payload.transcript)) and {context["conversation_language"], context["output_language"]} <= set(WORKSPACE_LANGUAGES)
    rec = await repo.create_session(
        owner_hash=request.state.owner,
        transcript=payload.transcript.strip(),
        language_context=context,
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
    session = await _load_session(request, session_id)
    context = session.language_context
    if context.get("compact") and payload.structured_output is not None:
        raise HTTPException(422, "Use the revision editor for generated documents.")
    edits = {}
    if payload.transcript is not None:
        if not payload.transcript.strip() or len(payload.transcript) > 20000:
            raise HTTPException(422, "Invalid transcript length")
        # An edited note is still part of the original workspace.
        context = dict(session.language_context)
        context["compact"] = (bool(session.language_context.get("compact")) or construction.matches(payload.transcript)) and {context["conversation_language"], context["output_language"]} <= set(WORKSPACE_LANGUAGES)
        if payload.transcript != session.transcript:
            edits = {"thread_id": f"thread-{session.id}-{uuid4().hex[:8]}", "status":"active",
                     "completeness_score":0, "missing_gaps":[],
                     "structured_output":{"_follow_ups":session.structured_output.get("_follow_ups",[])}}
    updated = await _save_session_record(
        request,
        session_id,
        transcript=payload.transcript,
        language_context=context,
        **(edits or {"structured_output":payload.structured_output}),
    )
    return {"session": updated.model_dump(mode="json")}


@router.delete("/sessions/{session_id}")
async def delete_session(request: Request, session_id: str) -> dict[str, bool]:
    """Delete a session."""
    await _load_session(request, session_id)
    repo: SessionRepository = request.app.state.repo
    if repo.pool is not None:
        deleted = await repo.delete_session(session_id)
    else:
        deleted = _get_memory_store(request).pop(session_id, None) is not None
        getattr(request.app.state, "reviews", {}).pop(session_id, None)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found.")
    return {"deleted": True}


@router.post("/sessions/{session_id}/stream")
async def stream_session(
    request: Request,
    session_id: str,
    override_use_case: str | None = None,
    use_cache: bool = True,
) -> EventSourceResponse:
    """Run the Orchestrator + selected subgraph (or replay cache) and stream SSE events."""
    session = await _load_session(request, session_id)
    settings = get_settings()
    cache = _get_response_cache(request)
    bypass = (not use_cache) or (
        request.headers.get("x-bypass-cache", "").strip().lower() == "true"
    )
    is_demo = cache.demo_cache.is_demo_transcript(session.transcript)
    previous = session.structured_output.get("_follow_ups", [])
    bypass = bypass or bool(previous)

    conversation = session.language_context.get("conversation_language", "en-IN")
    output = session.language_context.get("output_language", conversation)
    if not bypass and settings.enable_demo_cache and conversation == output:
        demo_fixture = cache.demo_cache.match(
            session.transcript, override_use_case=override_use_case
        )
        if demo_fixture is not None and demo_fixture.get("language", "en-IN") == conversation:
            cache.stats.demo_hits += 1
            cache.stats.tokens_saved += int(demo_fixture.get("tokens_used") or 0)
            delay_ms = (
                0
                if settings.environment == "test"
                else max(0, settings.demo_stream_step_delay_ms)
            )
            return EventSourceResponse(
                _stream_cached_snapshot(
                    request,
                    session,
                    demo_fixture,
                    cache_source="demo",
                    step_delay_ms=delay_ms,
                )
            )

    cache_key: str | None = None
    if settings.enable_response_cache:
        model_sig = (
            f"{settings.groq_fast_model}|{settings.groq_reasoning_model}|{settings.gemini_model}"
        )
        cache_key = build_cache_key(
            prompt_version=settings.cache_prompt_version,
            override_use_case=override_use_case,
            model_signature=f"{request.state.owner}|{model_sig}|{conversation}|{output}|indic-v4|{session.language_context.get('compact', False)}",
            transcript=session.transcript,
        )
        if not bypass:
            cached = await cache.get(cache_key)
            if cached is not None:
                return EventSourceResponse(
                    _stream_cached_snapshot(
                        request,
                        session,
                        cached,
                        cache_source="response_cache",
                    )
                )
            cache.stats.misses += 1

    graph_input: dict[str, Any] = {
        "session_id": session.id,
        "thread_id": session.thread_id,
        "follow_up_answers":previous,
        "transcript": session.transcript,
        "language_context": session.language_context,
        "skip_memory_index": is_demo,
    }
    if override_use_case:
        graph_input["override_use_case"] = override_use_case

    return EventSourceResponse(
        _stream_graph_execution(
            request,
            session,
            graph_input,
            thread_id=session.thread_id,
            response_cache=cache if (settings.enable_response_cache and not bypass) else None,
            cache_key=cache_key,
        )
    )


@router.post("/sessions/{session_id}/resume")
async def resume_session(
    request: Request,
    session_id: str,
    payload: ResumeSessionRequest,
) -> EventSourceResponse:
    """Resume an interrupted LangGraph session with one or more consolidated answers."""
    session = await _load_session(request, session_id)
    consolidated = _consolidate_answers(
        payload.answer,
        payload.answers,
        default_if_empty="skip",
    )
    if session.language_context.get("compact"):
        # Compact briefs have no suspended graph. Skipping needs no extraction.
        output = dict(session.structured_output)
        if consolidated != "skip" or not output.get("_brief") or not session.missing_gaps:
            raise HTTPException(409, "No open review to skip.")
        _close_questions(output)
        # Drafts prepared before skipping may contain the old questions.
        output["_brief"] = {**output["_brief"], "drafts": {}}
        for key in ("email_subject", "email_follow_up", "whatsapp_follow_up", "draft_action_message"):
            output.pop(key, None)
        saved = await _save_session_record(
            request, session.id, structured_output=output, missing_gaps=[], status="completed"
        )
        return EventSourceResponse(iter([_sse_event("complete", {"session": saved.model_dump(mode="json")})]))
    return EventSourceResponse(
        _stream_graph_execution(
            request,
            session,
            Command(resume={"answer": consolidated}),
            thread_id=session.thread_id,
        )
    )


@router.post("/sessions/{session_id}/refine")
async def refine_session(
    request: Request,
    session_id: str,
    payload: RefineSessionRequest,
) -> EventSourceResponse:
    """Continue a session with a consolidated voice/text follow-up using stored memory."""
    consolidated = _consolidate_answers(payload.follow_up, payload.answers)
    if not consolidated:
        raise HTTPException(
            status_code=422,
            detail="Provide a follow-up update or at least one answered detail.",
        )

    session = await _load_session(request, session_id)
    new_thread_id = f"thread-{session.id}-{uuid4().hex[:6]}"
    if not session.language_context.get("compact"):
        await _update_thread_id(request, session.id, new_thread_id)
        session = await _load_session(request, session_id)

    prior_follow_ups = list((session.structured_output or {}).get("_follow_ups") or [])
    updated_follow_ups = [*prior_follow_ups, consolidated]

    cache = _get_response_cache(request)
    is_demo = cache.demo_cache.is_demo_transcript(session.transcript)
    graph_input: dict[str, Any] = {
        "session_id": session.id,
        "thread_id": new_thread_id,
        "transcript": session.transcript,
        "language_context": session.language_context,
        "follow_up_answers": updated_follow_ups,
        "answered_fields": [] if payload.follow_up.strip() else [
            item.field.strip() for item in payload.answers if item.answer.strip()
        ],
        "active_use_case": session.use_case_id,
        "is_refine": True,
        "prior_output": session.structured_output or {},
        "skip_memory_index": is_demo,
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
    if not session.language_context.get("compact"):
        await _update_thread_id(request, session.id, new_thread_id)
        session = await _load_session(request, session_id)

    cache = _get_response_cache(request)
    is_demo = cache.demo_cache.is_demo_transcript(session.transcript)
    prior_follow_ups = list((session.structured_output or {}).get("_follow_ups") or [])
    graph_input = {
        "session_id": session.id,
        "thread_id": new_thread_id,
        "transcript": session.transcript,
        "language_context": session.language_context,
        "follow_up_answers": prior_follow_ups,
        "override_use_case": payload.use_case_id,
        "skip_memory_index": is_demo,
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


class PresentationRequest(BaseModel):
    language: Literal["kn-IN", "en-IN", "hi-IN"]
    format: Literal["email", "whatsapp", "note"] | None = None
    version: int = Field(ge=1)


@router.post("/sessions/{session_id}/presentation")
async def present_session(request: Request, session_id: str, payload: PresentationRequest) -> dict:
    """Change a summary or compose a draft without re-extracting facts or editing approvals."""
    session = await _load_session(request, session_id)
    output = session.model_copy(deep=True).structured_output
    brief = output.get("_brief")
    if not session.language_context.get("compact") or not brief or brief["version"] != payload.version:
        raise HTTPException(409, "Reopen the current brief before changing its output.")
    summaries = brief["summaries"]
    language = payload.language
    if language not in summaries:
        try:
            summaries[language] = await localized_summary(request.app.state.router, output, language)
        except (RuntimeError, TimeoutError, ValueError) as exc:
            raise HTTPException(502, "Translation unavailable. The English summary is saved.") from exc
    output["summary"] = summaries[language]
    output.pop("_translation_pending", None)
    for key in ("email_subject", "email_follow_up", "whatsapp_follow_up", "draft_action_message"):
        output.pop(key, None)
    drafts = brief.setdefault("drafts", {}).setdefault(language, {})
    if payload.format:
        fields = construction.FIELDS if "construction" in output else request.app.state.registry.get(session.use_case_id).brief_fields
        questions = [question_for(fields[g["field"]], language) for g in session.missing_gaps]
        drafts.update(document({**output, "prioritized_questions":questions}, language, payload.format))
    output.update(drafts)
    context = {**session.language_context, "output_language":language, "match_output":False}
    saved = await _save_session_record(request, session_id, structured_output=output, language_context=context)
    return {"session":saved.model_dump(mode="json")}
