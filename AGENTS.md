# AGENTS.md — WhatElse Coding Agent Guide

WhatElse is a voice-first, multi-agent Python + React workspace. Spoken audio or quick text is transcribed (`Groq Whisper` / `Sarvam` / `Gemini`), classified by a LangGraph Orchestrator (`backend/src/backend/agents/orchestrator.py`), and dispatched to domain plugin subgraphs (`freelancer`, `real_estate`, or `generic` fallback) backed by Neon Postgres (`pgvector` + `AsyncPostgresSaver`), streaming step-by-step trace events over SSE to a single-screen React + Vite studio UI.

---

## Exact Commands

| Task | Directory | Command |
| :--- | :--- | :--- |
| Start full dev stack | repo root | `./start.sh` |
| Run backend API | `backend/` | `uv run uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000` |
| Backend lint | `backend/` | `uv run ruff check src tests` |
| Backend tests | `backend/` | `uv run pytest -v` |
| Lockfile check | `backend/` | `uv lock --check` |
| Frontend dev | `frontend/` | `npm run dev` |
| Frontend type-check | `frontend/` | `npx tsc --noEmit --noUnusedLocals --noUnusedParameters` |
| Frontend build | `frontend/` | `npm run build` |

> **Flagged Gaps (`TODO`):**
> - `frontend/package.json` currently defines only `dev`, `build`, and `preview` (no `typecheck`, `lint`, or frontend `test` scripts yet).
> - `.env.example` does not yet list optional override vars supported by `config.py` (`GROQ_FAST_MODEL`, `GROQ_REASONING_MODEL`, `GEMINI_MODEL`, `DIRECT_DATABASE_URL`).

---

## Directory Map

```text
whatelse/
├── .agents/rules/                    # Modular Antigravity rules & style guide
├── backend/src/backend/
│   ├── main.py                       # FastAPI app, CORS, lifespan (DB, KeyPool, Graph)
│   ├── config.py                     # Pydantic Settings (multi-key CSV parsing)
│   ├── core/
│   │   ├── key_pool.py               # Round-robin KeyPool + 429 cooldown + exhaustion
│   │   ├── providers.py              # ProviderRouter (LLM, STT, TTS, 384-dim Embeddings)
│   │   └── observability.py          # structlog + LangSmith / Langfuse callbacks
│   ├── db/
│   │   ├── schema.sql                # pgvector extension, sessions, knowledge_chunks
│   │   ├── database.py               # AsyncConnectionPool (prepare_threshold=None) + saver
│   │   └── repositories.py           # SessionRepository CRUD + pgvector cosine lookup
│   ├── agents/
│   │   ├── state.py                  # BaseAgentState, RouteDecision, make_agent_event
│   │   ├── registry.py               # UseCaseRegistry & UseCaseSpec mapping
│   │   ├── orchestrator.py           # Top-level LangGraph classifier + fast refine lock
│   │   ├── memory.py                 # Shared pgvector lookup_similar_sessions / index
│   │   └── use_cases/
│   │       ├── freelancer/           # graph.py, prompts.py, schemas.py, tools.py
│   │       ├── real_estate/          # graph.py, prompts.py, schemas.py, tools.py
│   │       └── generic/              # graph.py, prompts.py, schemas.py, tools.py
│   └── api/
│       ├── health.py                 # GET /api/health
│       ├── speech.py                 # POST /api/transcribe, POST /api/tts
│       └── sessions.py               # /api/use-cases, /api/sessions + SSE stream/resume/refine/switch
└── frontend/src/
    ├── index.css                     # Warm Paper & Ink / Matte Obsidian tokens + utilities
    ├── api/client.ts                 # Typed REST + ReadableStream SSE client
    ├── hooks/useVoiceIntake.ts       # MediaRecorder + audio upload -> /api/transcribe
    ├── components/
    │   ├── AgentTracePanel.tsx       # Live & inspectable multi-agent trace panel
    │   └── CopyButton.tsx            # Accessible clipboard button with live status
    └── pages/Workspace.tsx           # Single-screen voice-first studio workspace
```

---

## Architectural Boundaries & Guardrails

- **LLM, Tool & Prompt Logic Stays in `backend/src/backend/`:** Never call LLM/STT/TTS APIs or embed prompts in `frontend/`. All provider keys live in `KeyPoolRegistry` via `ProviderRouter`.
- **Use-Case Isolation:** Each domain plugin lives under `backend/src/backend/agents/use_cases/<id>/` with isolated `schemas.py`, `prompts.py`, `tools.py`, and `graph.py`, registered in `registry.py`.
- **Structured Outputs on Groq:** Always route Groq structured schemas via `ProviderRouter.invoke_llm(..., structured_schema=...)` (which uses `method="json_schema"` for Groq). Do not switch Groq to tool-calling for optional fields.
- **Neon PgBouncer Compatibility:** Keep `prepare_threshold=None` on all pooled `psycopg` connections in `database.py`, and run DDL/migrations on `effective_direct_database_url`.
- **UI Presentation Boundary:** `frontend/` must use semantic CSS tokens from `frontend/src/index.css` (see `.agents/rules/style-guide.md`) and never reintroduce multi-field legacy forms.

---

## Verification Checklist Before Finishing Any Task

1. `cd backend && uv run ruff check src tests` — 0 lint errors.
2. `cd backend && uv run pytest -v` — all tests passing.
3. `cd frontend && npx tsc --noEmit --noUnusedLocals --noUnusedParameters` — 0 TypeScript errors.
4. `cd frontend && npm run build` — production Vite build succeeds.
5. Never commit `.env`, `.env.*` (except `.env.example`), or real API keys.
