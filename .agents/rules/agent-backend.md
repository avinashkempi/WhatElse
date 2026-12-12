# Backend Agent Rules (`backend/src/backend/`)

## 1. Use-Case Plugin Structure
- Every use case must live in its own folder: `backend/src/backend/agents/use_cases/<use_case_id>/` with `__init__.py`, `schemas.py`, `prompts.py`, `tools.py`, and `graph.py`.
- Register every new plugin in `build_default_registry()` (`backend/src/backend/agents/registry.py`) with a clear `description`, `examples`, `confidence_threshold`, and `build_subgraph`.
- Never put domain-specific prompts or schemas inside `orchestrator.py` or `api/sessions.py`.

## 2. Pydantic Schemas & LLM Calls
- All LLM calls must go through `ProviderRouter.invoke_llm(...)` (`backend/src/backend/core/providers.py`)—never instantiate `ChatGroq` or `ChatGoogleGenerativeAI` directly inside nodes.
- Keep Pydantic schemas flat and compatible with Groq's `method="json_schema"` (use `Field(...)` descriptions, `Literal` enums, and explicit `default=None` / `default_factory=list`).
- Always include deterministic Python tools (`tools.py`) and a Critic/Auditor node that cross-checks extracted output against the raw transcript.

## 3. State, Interrupts & Trace Events
- Emit rich trace events via `make_agent_event(...)` (`backend/src/backend/agents/state.py`) with `role`, `provider`, `model`, `duration_ms`, `tools_used`, `summary`, and `details`.
- Never duplicate `agent_events`: always return new events created with `make_agent_event` so `merge_agent_events` deduplicates across parent/subgraph boundaries.
- Only trigger `interrupt()` when critical fields are genuinely missing, never more than once per turn, and never when `state.get("is_refine")` is `True`.

## 4. Persistence & Streaming
- Keep `prepare_threshold=None` on `psycopg` / `AsyncConnectionPool` connections for Neon PgBouncer pooling.
- Best-effort `pgvector` operations (`agents/memory.py`) must catch expected DB/HTTP errors and never crash an agent response.
- Any SSE failure inside `_stream_graph_execution` (`api/sessions.py`) must emit `event: error` rather than dropping the stream silently.
