# WhatElse — System & Agent Architecture

## 1. End-to-End Request & Streaming Lifecycle

```mermaid
flowchart LR
    UI["Workspace.tsx (React 19)"] -->|"POST /api/transcribe (audio/webm)"| STT["ProviderRouter.transcribe\n(Groq Whisper -> Sarvam -> Gemini)"]
    UI -->|"POST /api/sessions"| SESS["SessionRepository (Neon Postgres)"]
    UI -->|"POST /api/sessions/{id}/stream\n/resume /refine /switch-use-case"| SSE["FastAPI EventSourceResponse"]
    SSE --> ORCH["LangGraph Orchestrator\n(orchestrator.py)"]
    ORCH -->|"confidence >= threshold"| PLUG["Plugin Subgraph\n(freelancer | real_estate | generic)"]
    PLUG -->|"agent_step, route, interrupt, complete"| SSE
    PLUG <-->|"AsyncPostgresSaver & pgvector"| DB[("Neon Postgres")]
```

### SSE Event Contract (`backend/src/backend/api/sessions.py`)
Every `POST` streaming endpoint (`/stream`, `/resume`, `/refine`, `/switch-use-case`) streams Server-Sent Events parsed by `streamAgentEndpoint` in [`frontend/src/api/client.ts`](frontend/src/api/client.ts):

| SSE Event | Payload | UI Behavior |
| :--- | :--- | :--- |
| `route` | `{ use_case_id, confidence, reasoning }` | Updates detected use-case pill and router rationale. |
| `agent_step` | `AgentStepEvent` (`event_id`, `agent`, `label`, `role`, `provider`, `model`, `duration_ms`, `tools_used`, `summary`, `details`) | Appends a live inspectable card to `AgentTracePanel`. |
| `interrupt` | `{ session, interrupt: { type, questions, completeness_score, missing_pillars, gaps } }` | Persists `status="awaiting_input"` and opens the follow-up clarification card. |
| `complete` | `{ session }` | Persists `structured_output` (including `_agent_trace` and `_follow_ups`) with `status="completed"`. |
| `error` | `{ detail }` | Surfaces non-fatal error banner without hanging the UI. |

---

## 2. Orchestrator & Subgraph State Machine

### Shared State (`backend/src/backend/agents/state.py`)
`BaseAgentState` carries `session_id`, `thread_id`, `transcript`, `follow_up_answers`, `override_use_case`, `active_use_case`, `is_refine`, `prior_output`, routing metadata, `completeness_score`, `missing_gaps`, `clarifying_questions`, `structured_output`, and `agent_events`.
- `merge_agent_events` deduplicates events by `event_id` so parent/subgraph handoffs and `interrupt()` loops never duplicate trace steps.

### Routing Policy (`backend/src/backend/agents/orchestrator.py`)
1. **Manual Override (`override_use_case`):** Locks immediately with `confidence=1.0`, `0ms` routing.
2. **Multi-Turn Refine (`is_refine=True` + `active_use_case`):** Locks onto `active_use_case` with `0ms` routing (skips redundant LLM classification).
3. **Fresh Intake:** Calls `ProviderRouter.invoke_llm(..., tier="fast", structured_schema=RouteDecision)` against `UseCaseRegistry.list_metadata()`. Dispatches to `freelancer` (`>= 0.75`) or `real_estate` (`>= 0.72`), otherwise falls back to `generic`.

### Subgraph Plugins (`backend/src/backend/agents/use_cases/`)
- **`freelancer/`:** `extractor_agent` (`ExtractedScope`) → `gap_auditor_agent` (`score_scope_completeness`, `compute_freelancer_risk_metrics`, `pgvector` past briefs, `AuditReport` critic check) → `clarify_gate` (interrupts once only if `score < 55`, `len(missing_pillars) >= 2`, and not `is_refine`) → `strategist_agent` (`StrategistOutput` + `pgvector` indexing).
- **`real_estate/`:** `property_extractor_agent` (`PropertyExtract`) → `site_audit_agent` (`score_property_readiness`, `calculate_price_metrics` `₹/sq.ft`, `pgvector` past visits, `PropertyAudit` critic check) → `real_estate_clarify_gate` (interrupts once only if `score < 50` and `len(missing_pillars) >= 2`) → `advisor_strategist_agent` (`PropertyStrategistOutput`).
- **`generic/`:** `fact_extractor_agent` (`GenericFacts`) → `gap_finder_agent` (`score_generic_clarity` 5W1H + `pgvector` lookup + `GenericGapOutput` with 60/40 deterministic/LLM blended score).

---

## 3. Provider Resilience & Database Contracts

- **`KeyPool` (`backend/src/backend/core/key_pool.py`):** Round-robin over comma-separated keys; `429` triggers temporary cooldown, `401/402/403` marks key exhausted, `404` skips unavailable model without burning the key.
- **`ProviderRouter` (`backend/src/backend/core/providers.py`):**
  - LLM: `fast` (`openai/gpt-oss-20b` → `gemini-flash-latest`), `reasoning` (`openai/gpt-oss-120b` → `openai/gpt-oss-20b` → `gemini-flash-latest`). Groq uses `method="json_schema"`.
  - STT: `groq` (`whisper-large-v3-turbo`) → `sarvam` (`saarika:v2.5`) → `gemini`.
  - TTS: `sarvam` / `elevenlabs` → `edge-tts` (`$0` fallback).
  - Embeddings (`384-dim`): `gemini-embedding-001` (`outputDimensionality=384`) → Hugging Face `BAAI/bge-small-en-v1.5`.
- **Database (`backend/src/backend/db/schema.sql` & `repositories.py`):**
  - `sessions` stores `structured_output JSONB` (including `_agent_trace` and `_follow_ups`), `missing_gaps JSONB`, and `completeness_score` so new use cases require zero SQL migrations.
  - `knowledge_chunks` stores `vector(384)` with an HNSW cosine index (`idx_knowledge_embedding`).
  - Pooled connections set `prepare_threshold=None` to prevent PgBouncer prepared-statement collisions on Neon.
