# WhatElse — Comprehensive Functional Audit & PowerPoint Blueprint

**Audit Scope:** Full-stack codebase review across `backend/src/backend/`, `frontend/src/`, `backend/tests/`, `backend/scripts/`, `docs/`, and deployment/build configs (`render.yaml`, `start.sh`, `backend/pyproject.toml`, `frontend/package.json`).  
**Status Legend:** `[Implemented]` = built end-to-end in code; `[Partial]` = partially implemented, manual/CLI-only, or missing automation; `[Mocked]` = static fixture/cached replay mode (where applicable).

---

## Section 1: Executive Overview (The "What" & "Why")

### App Purpose
**WhatElse** is a voice-first, multilingual, multi-agent workspace that transforms unstructured spoken notes, call recaps, and site-visit observations into verified structured briefs, gap audits, and client-ready follow-ups (`Workspace.tsx`, `orchestrator.py`). It solves the costly "hidden blind spot" problem—where freelancers miss scope/revision boundaries, property buyers overlook legal/hidden charges, and general planners leave owners or timelines ambiguous—before commitments or payments are made (`use_cases/freelancer/`, `use_cases/real_estate/`, `use_cases/generic/`). Beyond analysis, it closes the loop with immutable, versioned client review links for one-click approval or change requests (`reviews.py`, `Review.tsx`).

### Target Users & Roles
Every persona supported by the implemented codebase:

1. **Workspace Owner / Primary End User (No login; browser-held capability key)**
   - **Identity Mechanism:** Identified via a client-generated 64-hex `whatelse_workspace` key sent in `X-Workspace-Key` (or `whatelse_workspace` HTTP-only cookie), stored server-side as a SHA-256 `owner_hash` (`ownership.py`, `client.ts`).
   - **Supported Sub-Personas:**
     - **Freelancer / Consultant:** Captures client discovery calls to extract deliverables, budgets, timelines, and revision caps, audit scope-creep risk, and send WhatsApp/Email follow-ups (`use_cases/freelancer/`).
     - **Real Estate Buyer / Renter / Advisor:** Logs property site visits to compute deterministic `₹/sq.ft` pricing, audit RERA/OC/Khata and hidden costs, and message brokers/owners (`use_cases/real_estate/`).
     - **General Planner / Note-Taker:** Captures brainstorms, events, or operational notes in any supported language via the Universal Gap Finder (`use_cases/generic/`) or Quick Brief mode (`brief.py`).
   - **Capabilities:** Record live mic audio, upload audio clips (≤ 25 MB), type notes, select input/output languages (22 Indian languages + English), run Quick Brief or Detailed multi-agent flows, answer staged missing-detail questions, refine sessions via voice/text, switch focus areas (`switch-use-case`), edit transcripts inline, listen via TTS, manage saved session history, and create/revoke/finalize/export client review snapshots (`Workspace.tsx`, `sessions.py`, `reviews.py`).

2. **Guest Reviewer (Client / Broker / Stakeholder)**
   - **Identity Mechanism:** Unauthenticated bearer-link holder visiting `#review/{64-hex-token}` (`App.tsx`, `Review.tsx`, `POST /api/review` with `credentials: "omit"` in `client.ts`).
   - **Capabilities:** View one immutable, versioned snapshot (`Scope summary`, `Visit recap`, `Email`, `WhatsApp`, or `Action note`) for 7 days and submit **one** decision: `Approve v{N}` or `Request changes` (with mandatory feedback up to 3,000 chars) (`reviews.py`, `Review.tsx`). Isolated from the owner's raw transcript, internal notes, and other draft formats.

3. **Platform Operator / Database Administrator (`[Partial]` — CLI, env & SQL only; no Admin UI)**
   - **Identity Mechanism:** Direct environment, Neon Postgres, and CLI access (`config.py`, `docs/approvals.md`, `docs/languages.md`).
   - **Capabilities:** Configure comma-separated provider API key pools and LangSmith/Langfuse tracing (`config.py`, `observability.py`), refresh zero-token demo fixtures (`scripts/record_demo_cache.py`), run paid Kannada smoke checks (`scripts/check_kannada.py`), inspect system health (`GET /api/health`), and manually reassign legacy `owner_hash IS NULL` sessions via SQL (`docs/approvals.md`).

### Core Value Proposition
- **Zero-Form Voice-First Studio:** Replaces multi-field intake forms with a single-screen mic/text deck (`Workspace.tsx`) that handles long recordings via client-side silence-aware WAV segmentation (`audioSegments.ts`).
- **Deterministic Guardrails + Critic Agents:** Never trusts a single LLM pass. Python scorers (`score_scope_completeness`, `score_property_readiness`, `score_generic_clarity`, `calculate_price_metrics`, `validation.py`) enforce mathematical accuracy and reject vague terms (`TBD`, `ASAP`, `ನಿರ್ಧರಿಸಿಲ್ಲ`) while Critic/Auditor agents cross-check extractions against raw transcripts to flag hallucinations (`freelancer/graph.py`, `real_estate/graph.py`).
- **Dual-Speed Execution (Quick Brief vs. Detailed Graph):** Offers a low-latency **Quick Brief** path for Kannada/English (`brief.py` — single structured `BriefUpdate` call + on-demand draft generation) alongside a full 3-agent LangGraph workflow with `pgvector` historical memory and smart `interrupt()` check-ins (`orchestrator.py`).
- **Indic-Native Intelligence:** Supports 22 scheduled Indian languages + English (`languages.py`), normalizes Kannada scale words (`ಸಾವಿರ`, `ಲಕ್ಷ`, `ಕೋಟಿ`) and spoken self-corrections (`ಅಲ್ಲ` in `kannada.py`), and verifies/repairs wrong-script LLM fields automatically (`mismatched_prose` in `providers.py`).
- **Free-Tier Production Resilience:** Multi-account `KeyPool` rotation with automatic `429` cooldowns (`key_pool.py`), cross-provider chains across Groq, Gemini, Sarvam, Hugging Face, ElevenLabs, and `$0` `edge-tts` (`providers.py`), plus exact-match Postgres/LRU caching and zero-token demo replays (`cache.py`).

---

## Section 2: Functional Requirements & Feature Audit

### Module 1: Workspace Ownership, Identity & Isolation

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **Zero-Login Workspace Key & Isolation** | `[Implemented]` | Automatically isolates each user's saved briefs, similarity search, and review history without requiring sign-up or passwords. | `ownership.py` (`workspace_key`), `client.ts` (`localStorage` `whatelse_workspace` + `X-Workspace-Key` header), `sessions.owner_hash` SHA-256 index (`schema.sql`, `repositories.py`) | Eliminates onboarding friction for quick voice capture while preventing cross-user session leakage. |
| **Multi-Device / Account Auth & Session Sync** | `[Partial]` | Not built as user login/OAuth. Clearing browser storage or switching browsers creates a new isolated workspace; pre-upgrade `owner_hash IS NULL` rows require manual SQL recovery. | `docs/approvals.md` (manual `UPDATE sessions` SQL runbook), `ownership.py` | Keeps MVP frictionless, but creates account-recovery risk if browser storage is cleared. |

### Module 2: Voice, Audio & Text Intake

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **Live Mic Recording & Waveform** | `[Implemented]` | One-tap browser recording with live animated soundprint waveform, timer, and stop-to-transcribe flow. | `useVoiceIntake.ts` (`MediaRecorder` Opus/MP4), `StudioMark.tsx` (`Waveform`), `Workspace.tsx` | Lets users dump raw thoughts immediately after a call or site visit with minimal cognitive load. |
| **Client-Side Silence-Aware Audio Chunking** | `[Implemented]` | Automatically splits recordings > 29s into 16 kHz mono WAV segments at quiet 100ms boundaries (in pairs) to respect STT endpoint limits. | `audioSegments.ts` (`decodeLongAudio`, `segments`, `wav`), `useVoiceIntake.ts` | Supports multi-minute voice memos without hitting 30s STT provider caps or dropping frames. |
| **Audio File Upload** | `[Implemented]` | Allows uploading pre-recorded audio files up to 25 MB for transcription and brief generation. | `Workspace.tsx` (`handleFileUpload`), `speech.py` (`POST /api/transcribe`, `MAX_AUDIO_BYTES`) | Supports WhatsApp voice notes or external phone recordings captured offline. |
| **Multi-Provider STT & Low-Confidence Gate** | `[Implemented]` | Transcribes audio via Groq (`whisper-large-v3-turbo`), Sarvam (`saaras:v4`), or Gemini fallback; pauses auto-submit if detected confidence `< 0.70` or chunks mix languages. | `providers.py` (`transcribe`), `speech.py`, `Workspace.tsx` (`submitRecording`) | Prevents corrupted or misidentified-language transcripts from triggering wasted LLM runs. |
| **Quick Text Composer & Saved Examples** | `[Implemented]` | Text input bar plus 4 one-click sample cards (including Kannada) with a `Live mode` toggle to switch between cached demos and live API runs. | `Workspace.tsx` (`DEMO_SAMPLES`, `demoLiveMode`), `demo_cache/*.json` | Enables instant evaluation without a microphone and zero-token demos when `Live mode` is off. |
| **Inline Note Editing & Re-Analysis** | `[Implemented]` | Lets users edit saved transcripts inline; changing text resets the session's LangGraph thread and clears stale outputs while preserving `_follow_ups`. | `Workspace.tsx` (`handleSaveTranscriptEdit`), `sessions.py` (`PATCH /api/sessions/{session_id}`) | Fixes STT mishearings (names, numbers) before re-running extraction. |

### Module 3: Multilingual & Indian Language Intelligence

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **23-Locale Registry & Script Detection** | `[Implemented]` | Supports English + 22 scheduled Indian languages (11 `DIRECT`, 12 `beta`) with offline Unicode-block & Romanized-Kannada detection. | `languages.py` (`LANGUAGES`, `DIRECT`, `detect`, `Preferences`), `GET /api/languages`, `POST /api/detect-language` | Enables regional-language voice capture while keeping provider-specific codes out of persisted records. |
| **Kannada Scale & Correction Normalization** | `[Implemented]` | Converts Kannada number words/scales (`ಒಂದು`..`ನೂರು`, `ಸಾವಿರ`, `ಲಕ್ಷ`, `ಕೋಟಿ`), durations (`ವಾರ`, `ತಿಂಗಳು`, etc.), and spoken corrections (`₹50,000 ಅಲ್ಲ, ₹60,000`) on a working copy while preserving raw transcript. | `kannada.py` (`normalize_amounts`, `duration_digits`), `freelancer/tools.py` (`explicit_terms`), `real_estate/tools.py` (`_parse_indian_currency_inr`) | Eliminates LLM arithmetic errors on Indian currency units and spoken self-corrections. |
| **Mixed-Language Routing & Script Repair** | `[Implemented]` | Supports separate conversation vs. output languages (e.g., Kannada questions + English drafts); checks generated fields for wrong scripts and repairs up to 4 short fields via translation. | `providers.py` (`invoke_llm`, `translate`), `languages.py` (`mismatched_prose`) | Lets vernacular speakers review questions comfortably while producing English client deliverables. |
| **On-Demand Translation & Presentation Switch** | `[Implemented]` | Provides inline "View in ಕನ್ನಡ / English" toggles on summaries/transcripts and instant Kannada/English switching on Quick Briefs without re-extracting facts. | `LanguageControls.tsx` (`Translation`), `POST /api/translate`, `POST /api/sessions/{id}/presentation`, `brief.py` (`localize`) | Avoids re-running expensive agents just to change output language or compose a draft. |
| **TTS Voice Readback** | `[Implemented]` | Reads aloud summaries, follow-up drafts, and clarification questions using Sarvam (`bulbul:v3`), ElevenLabs, `$0` `edge-tts`, or browser `speechSynthesis` fallback. | `speech.py` (`POST /api/tts`), `providers.py` (`synthesize`), `Workspace.tsx` (`handleSpeakOutput`) | Supports hands-free review on the go and accessibility. |

### Module 4: Multi-Agent Orchestration & Domain Workflows

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **LangGraph Orchestrator & Refine Lock** | `[Implemented]` | Classifies fresh transcripts into `freelancer`, `real_estate`, or `generic` using confidence thresholds (`0.75` / `0.72`); locks `active_use_case` at 0ms on `/refine` or manual overrides. | `orchestrator.py` (`build_orchestrator_graph`), `state.py` (`RouteDecision`, `BaseAgentState`) | Eliminates misclassification drift and redundant router latency on follow-up turns. |
| **Plugin Registry & One-Click Focus Switch** | `[Implemented]` | Dynamic plugin registry powers UI dropdowns and lets users re-run a misclassified note under another domain on a fresh checkpoint thread. | `registry.py` (`UseCaseRegistry`, `build_default_registry`), `GET /api/use-cases`, `POST /api/sessions/{id}/switch-use-case` | Recovers instantly from ambiguous transcripts and keeps domain logic modular. |
| **Quick Brief Compact Mode (`kn-IN` / `en-IN`)** | `[Implemented]` | Streamlined 3-node path (`brief_input` → `brief_facts` → `brief_summary`) extracting incremental fact deltas (`BriefUpdate`), validating numeric consistency, tracking versioned change history, and composing WhatsApp/Email/Note drafts on demand. | `brief.py` (`add_brief_nodes`, `_merge`, `_present`, `document`), `sessions.py` (`present_session`), `Workspace.tsx` | Cuts latency and token cost for everyday Kannada/English notes by deferring full draft generation until requested. |
| **Freelancer Brief 3-Agent Subgraph** | `[Implemented]` | Extracts scope facts (`ExtractedScope`), computes 5-pillar completeness (`0–100%`) and scope-creep risk (`low`/`medium`/`high`), audits hallucinations via Critic + `pgvector` past briefs (`AuditReport`), and drafts prioritized questions + WhatsApp/Email follow-ups (`StrategistOutput`). | `agents/use_cases/freelancer/` (`graph.py`, `prompts.py`, `schemas.py`, `tools.py`) | Protects freelancer margins against uncapped revisions, missing budgets, and vague acceptance criteria. |
| **Real Estate Site Visit 3-Agent Subgraph** | `[Implemented]` | Extracts property specs (`PropertyExtract`), deterministically calculates `₹/sq.ft` (`calculate_price_metrics`) and 5-pillar readiness, audits RERA/OC/Khata & hidden cost risks (`PropertyAudit`), and drafts a deal verdict + broker/owner follow-ups (`PropertyStrategistOutput`). | `agents/use_cases/real_estate/` (`graph.py`, `prompts.py`, `schemas.py`, `tools.py`) | Stops buyers/renters from paying token advances before legal titles and all-in costs are verified. |
| **Universal Gap Finder (`generic`) Subgraph** | `[Implemented]` | Extracts intent, category, facts, and implicit assumptions (`GenericFacts`), scores 5W1H signals (`score_generic_clarity`), blends 60% deterministic + 40% LLM readiness score, and outputs next steps + shareable action note (`GenericGapOutput`). | `agents/use_cases/generic/` (`graph.py`, `prompts.py`, `schemas.py`, `tools.py`) | Handles any ad-hoc plan or brainstorm that falls outside specialized plugins. |
| **Zero-Token Delta Refresh & Gap Pruning** | `[Implemented]` | On `/resume` or `/refine`, `route_after_extract` routes to `refresh_metrics` to deterministically recompute scores and drop resolved gaps without re-invoking the reasoning Critic LLM. | `freelancer/graph.py` (`refresh_metrics`), `real_estate/graph.py` (`refresh_metrics`), `state.py` (`prune_resolved_gaps`) | Saves reasoning-tier tokens and cuts turn-around time during iterative Q&A. |

### Module 5: Human-in-the-Loop Clarification & Multi-Turn Refinement

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **Smart LangGraph `interrupt()` Check-In** | `[Implemented]` | Pauses execution once only when critically underspecified (`score < 55` Freelancer / `< 50` Real Estate AND `>= 2` pillars missing), and never interrupts during `/refine` or `skip`. | `freelancer/graph.py` (`clarify_gate`), `real_estate/graph.py` (`real_estate_clarify_gate`), `sessions.py` (`resume_session`) | Avoids nagging users on mostly complete notes while catching high-risk blind spots early. |
| **Per-Gap Voice/Text Staging & Consolidation** | `[Implemented]` | Displays each gap as an interactive card with a "Why?" rationale, inline typing, and per-card mic recording, staged into a consolidated summary bar before submitting once. | `MissingDetailCard.tsx`, `ConsolidatedReviewBar.tsx`, `sessions.py` (`_consolidate_answers`, `/resume`, `/refine`) | Prevents repetitive single-question chat ping-pong; users answer whatever they know in one batch. |

### Module 6: Client Output Versioning & Guest Approval Workflow

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **Versioned Snapshots & State Machine** | `[Implemented]` | Tracks immutable revisions per format (`scope`, `visit`, `email`, `whatsapp`, `note`) across states: `draft` → `pending` → `approved` / `changes` / `revoked` / `expired` → `finalized`. | `reviews.py` (`Revision`, `OwnerAction`, `output_reviews` table in `schema.sql`), `FollowUpDraftCards.tsx` | Gives freelancers and advisors an auditable paper trail of exactly what text a client approved. |
| **Single-Decision Guest Review Links** | `[Implemented]` | Generates a 7-day HMAC-SHA256 bearer link (`#review/{token}`, hashed via SHA-256 in DB) where external reviewers can approve or request changes once, with live polling every 5s in the owner UI. | `reviews.py` (`POST /api/review`, `_token`, `_digest`), `Review.tsx`, `ReviewReceipt.tsx`, `FollowUpDraftCards.tsx` | Eliminates "he said / she said" disputes over scope or price without forcing clients to create accounts. |
| **Finalization, Copy & Export** | `[Implemented]` | Approved versions can be locked (`finalized`) and downloaded as `{format}-v{version}.txt` or copied with accessible clipboard announcements. | `FollowUpDraftCards.tsx` (`ExportFinal`), `CopyButton.tsx` | Produces clean, portable handoff artifacts ready for contracts or CRM notes. |
| **Direct Messaging Dispatch (WhatsApp / Email API)** | `[Partial]` | Not built. Drafts and review links are copied manually or opened in a new tab; no Twilio/WhatsApp Business or SMTP/Resend integration sends messages automatically. | `FollowUpDraftCards.tsx`, `docs/approvals.md` | Keeps MVP free of messaging credentials/compliance overhead, but requires manual copy-paste. |

### Module 7: Streaming, Memory, Caching & Infrastructure Resilience

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **Real-Time SSE & Sanitized Public Trace** | `[Implemented]` | Streams `route`, `agent_step`, `preview`, `interrupt`, `complete`, and `error` events over `POST` SSE, stripping raw model/token/latency telemetry from public UI milestones. | `sessions.py` (`_stream_graph_execution`, `_sanitize_public_trace_event`), `client.ts` (`streamAgentEndpoint`), `AgentTracePanel.tsx` | Makes multi-agent reasoning transparent and calm for end users without exposing internal stack details. |
| **Owner-Scoped `pgvector` Semantic Memory** | `[Implemented]` | Indexes completed session summaries as 384-dim embeddings (Gemini `gemini-embedding-001` → HF `BAAI/bge-small-en-v1.5`) in an HNSW index and retrieves top-2 similar past sessions scoped to `owner_hash`. | `memory.py`, `repositories.py` (`upsert_knowledge_chunk`, `search_similar_chunks`), `knowledge_chunks` (`schema.sql`) | Surfaces recurring blind spots from the user's own past deals/briefs without leaking across users. |
| **Dual Caching (Demo Fixtures + Response Cache)** | `[Implemented]` | Serves committed `demo_cache/*.json` presets at 0 tokens (with simulated SSE step delay), and caches exact transcript+owner+language+model SHA-256 hits in LRU memory + Postgres (`response_cache`) for 7 days. | `cache.py` (`DemoFixtureCache`, `ResponseCache`, `build_cache_key`), `sessions.py` (`stream_session`) | Protects free-tier provider quotas and enables instant repeatable demos. |
| **Multi-Key `KeyPool` & Provider Fallbacks** | `[Implemented]` | Rotates comma-separated API keys round-robin per provider; `429` cools down a key (60s or `Retry-After`), `401`/`402`/`403` exhausts it, `404` skips model, and failures cascade across Groq → Gemini → Sarvam (and `edge-tts`). | `key_pool.py` (`KeyPool`, `KeyPoolRegistry`), `providers.py` (`execute_with_pool`, `ProviderRouter`) | Delivers high availability on free-tier API quotas without single-key rate-limit crashes. |
| **Postgres Persistence & Concurrency Guards** | `[Implemented]` | Persists LangGraph checkpoints (`AsyncPostgresSaver`) and sessions in Neon Postgres (`prepare_threshold=None` for PgBouncer), guards concurrent updates (`session_run` 409 lock + `expected_updated_at` optimistic lock), and falls back to in-memory stores if DB is absent. | `database.py` (`DatabaseManager`), `repositories.py`, `sessions.py` | Prevents race conditions and PgBouncer prepared-statement errors in serverless Postgres. |

### Module 8: UI/UX, Observability & Operations

| Feature Name | Status | What It Does | Technical Backing | Business / User Value |
| :--- | :--- | :--- | :--- | :--- |
| **Dual-Theme Studio UI & Accessibility** | `[Implemented]` | Warm Paper & Ink (light) / Matte Obsidian (dark) design tokens, FOUC-free theme toggle, WAI-ARIA tabs with arrow-key navigation, `aria-live="polite"` announcer, and Render cold-start banner (`wakingBackend`). | `index.css`, `index.html`, `Workspace.tsx`, `.agents/rules/style-guide.md` | High-craft, calm reading/editing experience across desktop and mobile viewports. |
| **Session History Drawer** | `[Implemented]` | Slide-over `<dialog>` listing up to 20 recent briefs with language badges, latest review decision chips, one-click restore, and cascading delete. | `Workspace.tsx` (`historyDialog`), `GET /api/sessions`, `DELETE /api/sessions/{id}` | Lets users revisit ongoing briefs and track client approval statuses across projects. |
| **Health Endpoint & LLM Observability** | `[Implemented]` | Reports DB/`pgvector` health, live `KeyPool` counts, and cache hit/token savings; integrates `structlog` plus optional LangSmith or Langfuse callbacks. | `health.py` (`GET /api/health`), `observability.py`, `providers.py` | Gives operators instant visibility into provider exhaustion, DB status, and token consumption. |
| **Automated Test & Verification Suite** | `[Partial]` | Comprehensive offline backend `pytest` suite (9 files) + `ruff` + Kannada live smoke script; frontend relies on manual `tsc`/`vite build` with no unit/E2E test scripts in `package.json`. | `backend/tests/*.py`, `backend/scripts/check_kannada.py`, `frontend/package.json` | Strong backend regression safety, but frontend UI/SSE interactions lack automated CI tests. |

---

## Section 3: End-to-End Workflows (How It Works & Why)

### Workflow 1: Voice/Text Intake → Multi-Agent Analysis → Smart Interrupt & Consolidated Resume
1. **Trigger & User Goal:** User opens WhatElse, records a voice note (or uploads audio / types text), and wants a complete, risk-checked brief without missing critical commercial or legal details.
2. **Step-by-Step Flow:**
   - **Step 1 (Intake & STT):** User taps mic (`Workspace.tsx`) → `useVoiceIntake.ts` records Opus/MP4 (or segments > 29s audio into 16 kHz WAV chunks via `audioSegments.ts`) → `POST /api/transcribe` routes via `ProviderRouter.transcribe` (Groq Whisper → Sarvam `saaras:v4` → Gemini) → returns transcript + detected language (`speech.py`). If `auto` confidence `< 0.70`, UI holds transcript for manual review.
   - **Step 2 (Session Creation):** User submits → `POST /api/sessions` resolves `Preferences` (`languages.py`) and inserts a row in `sessions` with `owner_hash` (`repositories.py`) → returns `SessionRecord` (`sessions.py`).
   - **Step 3 (SSE Streaming & Routing):** Frontend opens `POST /api/sessions/{id}/stream` (`client.ts`). Backend checks `DemoFixtureCache` and `ResponseCache` first; on miss, invokes compiled LangGraph (`orchestrator.py`). `orchestrator_router` classifies into `freelancer`, `real_estate`, or `generic` (fast tier `RouteDecision`) and emits `event: route`.
   - **Step 4 (Extract → Audit → Smart Gate):** Subgraph Extractor (`extractor_agent` / `property_extractor_agent`) extracts grounded JSON → Auditor (`gap_auditor_agent` / `site_audit_agent`) runs deterministic Python scorers + `pgvector` similarity lookup + reasoning Critic check → emits `agent_step` events. If score `< 55` (Freelancer) or `< 50` (Real Estate) AND `>= 2` pillars are missing, `interrupt()` pauses execution, persists `status="awaiting_input"` + checkpoint (`AsyncPostgresSaver`), and emits `event: interrupt`.
   - **Step 5 (Staged Clarification & Resume):** UI renders `MissingDetailCard` grid + `ConsolidatedReviewBar`. User records/types answers (or clicks `Skip`) → `POST /api/sessions/{id}/resume` (`Command(resume={"answer": consolidated})`) re-runs Extractor → `route_after_extract` jumps to zero-token `refresh_metrics` (`prune_resolved_gaps`) → Strategist drafts summary, questions, WhatsApp, and Email, indexes summary in `knowledge_chunks`, saves `status="completed"`, caches snapshot in `response_cache`, and emits `event: complete`.
3. **Why This Flow Works:** Splitting extraction (fast tier, low temp) from auditing (deterministic Python + reasoning Critic) stops hallucinated pricing/dates. Pausing via `interrupt()` only when severely incomplete avoids annoying users with unnecessary questions, while staging all gap answers into one `/resume` turn eliminates chat ping-pong.

### Workflow 2: Quick Brief (Compact Kannada/English Mode) & On-Demand Presentation
1. **Trigger & User Goal:** User speaks or types a note in Kannada or English with "Quick brief" checked (default on `Workspace.tsx`), seeking fast structured facts and selective draft generation.
2. **Step-by-Step Flow:**
   - **Step 1:** `POST /api/sessions` sets `language_context.compact = true` when both conversation and output languages are within `{"kn-IN", "en-IN"}` (`sessions.py`).
   - **Step 2:** `orchestrator.py` conditional edge from `START` routes directly to `brief_input` (using `app.state.brief_graph`, skipping per-node Postgres checkpoints).
   - **Step 3:** `brief_input` applies `normalize_amounts` and `duration_digits` (`kannada.py`) and translates Kannada inputs `<= 2000` chars to English via Sarvam if numeric counts match (`_translate`), emitting an English `preview` event (`brief.py`).
   - **Step 4:** `brief_facts` makes a single interactive `BriefUpdate` structured call (`6s` timeout), merges confirmed/unconfirmed/conflicting deltas via `_merge` (enforcing `confirmed()` and `explicit_terms`), computes domain metrics (`brief_metrics`), and `brief_summary` localizes the summary via `localize()` if `output_language == "kn-IN"`.
   - **Step 5:** On completion, user toggles `ಕನ್ನಡ` / `English` or clicks `WhatsApp` / `Email` / `Action note` → `POST /api/sessions/{id}/presentation` updates `structured_output` deterministically via `document()` (`brief.py`) or `localize()` without re-running extraction (`sessions.py`).
3. **Why This Flow Works:** Combining routing and extraction into one fast structured call with deterministic delta merging cuts token usage and latency dramatically, while numeric-preservation checks (`_numbers(text) == _numbers(translated)`) guarantee translations never corrupt INR budgets or timelines.

### Workflow 3: Multi-Turn Refinement (`/refine`) & Misclassification Override (`/switch-use-case`)
1. **Trigger & User Goal:** On a completed brief, the user wants to add new details, fix a gap, or re-evaluate the note under a different domain lens (e.g., `generic` → `freelancer`).
2. **Step-by-Step Flow:**
   - **Refinement Path:** User fills `MissingDetailCard` / `ConsolidatedReviewBar` on the `Open questions` tab → `POST /api/sessions/{id}/refine` creates a new `thread_id`, appends the consolidated update to `_follow_ups`, and sets `is_refine=True` + `active_use_case` + `prior_output`. `orchestrator_router` locks onto `active_use_case` in `0ms` (`session_memory_lock`). Subgraph re-extracts with combined history, takes `refresh_metrics` (skipping Critic LLM), and regenerates Strategist outputs (or merges delta into `_brief` in Quick Brief mode).
   - **Override Path:** User selects another domain in the `Focus` dropdown (`Workspace.tsx`) → `POST /api/sessions/{id}/switch-use-case` sets `override_use_case` on a fresh `thread_id` → `orchestrator_router` locks to the selected plugin at `confidence=1.0` and runs its full subgraph cleanly.
3. **Why This Flow Works:** Locking the route and bypassing full LLM re-auditing on `/refine` keeps follow-up turns fast and cheap, while spawning a new `thread_id` on `/switch-use-case` prevents old domain state from polluting the new plugin subgraph.

### Workflow 4: Versioned Deliverable Review & Single-Decision Guest Approval
1. **Trigger & User Goal:** Workspace owner has a generated `Scope summary`, `Visit recap`, `Email`, `WhatsApp`, or `Action note` and wants formal external sign-off from a client or broker without forcing them to log in.
2. **Step-by-Step Flow:**
   - **Step 1 (Edit & Request):** In `FollowUpDraftCards.tsx`, owner edits text (`action: "save"`) or clicks `Request approval` → `Client preview` modal note → `POST /api/sessions/{sid}/reviews` (`action: "request"`).
   - **Step 2 (Snapshot & Token Issue):** Backend (`reviews.py`) locks the session row (`FOR UPDATE`), creates/transitions immutable `Revision` in `output_reviews` (`state="pending"`, `expires_at = now + 7 days`), computes HMAC-SHA256 `_token(workspace_key, sid, item)`, and stores only SHA-256 `token_hash` in Postgres. UI displays `#review/{token}` link.
   - **Step 3 (Guest Decision):** Client opens `#review/{token}` (`Review.tsx`) → `POST /api/review` (token in JSON body, `credentials: "omit"`). Client inspects frozen snapshot and clicks `Approve v{N}` (`decision="approved"`) or `Request changes` (`decision="changes"` + required feedback). Backend locks decision (`409` on any second attempt).
   - **Step 4 (Owner Sync & Finalize):** Owner's `FollowUpDraftCards` polls every 5s while `pending` (and on tab focus). Once `approved`, owner clicks `Finalize v{N}` (`state="finalized"`) and downloads `{format}-v{version}.txt`. If `changes`, owner clicks `Create revision` for `v{N+1}`.
3. **Why This Flow Works:** Storing only `token_hash` and sending tokens in `POST` bodies keeps credentials out of server URL access logs, while row-level locking (`FOR UPDATE`) and optimistic `(version, state)` checks prevent race conditions between owner revocation and guest submission.

### End-to-End Architecture & Primary Workflow Diagram
```mermaid
flowchart TD
    U["Workspace Owner (Browser + localStorage Key)"] -->|"Mic / Audio <=25MB / Text"| STT["Speech Layer (/api/transcribe)\nGroq Whisper -> Sarvam saaras:v4 -> Gemini"]
    STT -->|"Transcript + Locale"| SESS["Session API (/api/sessions)\nowner_hash + Language Preferences"]
    SESS -->|"POST /stream (SSE)"| CACHE{"Demo / Response Cache Hit?"}
    CACHE -->|"Yes (0 tokens)"| REPLAY["Replay Cached Snapshot via SSE"]
    CACHE -->|"No"| COMPACT{"Quick Brief?\n(compact & kn/en)"}

    COMPACT -->|"Yes (brief_graph)"| BRIEF["brief_input (Kannada Norm) -> brief_facts -> brief_summary"]
    COMPACT -->|"No (full graph)"| ORCH["LangGraph Orchestrator (orchestrator.py)\nRouteDecision or Refine Lock"]

    ORCH -->|"conf >= 0.75"| FL["Freelancer Subgraph\nExtractor -> Auditor + pgvector -> Gate -> Strategist"]
    ORCH -->|"conf >= 0.72"| RE["Real Estate Subgraph\nExtractor -> Site Auditor + Rs/sqft -> Gate -> Advisor"]
    ORCH -->|"Fallback"| GN["Generic Subgraph\nFact Extractor -> 5W1H Gap Finder"]

    FL & RE -->|"Score < Threshold & >=2 Pillars Missing"| INTR["LangGraph interrupt()\nEmit SSE interrupt -> awaiting_input"]
    INTR -->|"MissingDetailCard + ConsolidatedReviewBar"| RESUME["POST /resume -> refresh_metrics -> Strategist"]

    BRIEF & FL & RE & GN & RESUME -->|"SSE: route, agent_step, complete"| DB[("Neon Postgres\nsessions + knowledge_chunks (pgvector)\n+ output_reviews + Checkpointer")]
    DB -->|"Drafts & Approvals Tab"| REV["Owner Snapshot Versioning (/api/sessions/{id}/reviews)\ndraft -> pending (7d HMAC link) -> approved / changes -> finalized"]
    REV -->|"Client opens #review/{token}"| GUEST["Guest Review Page (Review.tsx)\nPOST /api/review (Single Decision)"]
    GUEST -->|"5s Poll / Focus Sync"| REV
```

---

## Section 4: PowerPoint Presentation Blueprint (11 Slides)

### Slide 1: Title — WhatElse: Speak Freely. Spot What's Missing.
- **Key Message:** WhatElse turns messy spoken notes into risk-audited briefs, client-ready follow-ups, and trackable approvals in one voice-first workspace.
- **On-Slide Bullet Points:**
  - Single-screen voice & text studio built for freelancers, property buyers, and multilingual teams
  - Deterministic guardrails catch scope creep, legal blind spots, and missing numbers before you commit
  - Supports 22 Indian languages + English, including Kannada scale & correction intelligence
  - Closes the loop with zero-login, single-decision client approval links
- **Suggested Visual:** Full-bleed hero screenshot of `Workspace.tsx` in Warm Paper & Ink light mode showing the `StudioMark` soundprint mic deck, language selectors, and 4 example cards.
- **Speaker Notes:** Introduce WhatElse as a practical antidote to post-call chaos: people already capture messy voice notes, yet critical commercial or legal gaps still slip through. Highlight that this is a live, full-stack multi-agent system—not a prompt wrapper—built for real-world Indian workflows and zero-friction client sign-off.

### Slide 2: The Problem — Why Unstructured Notes Leak Margin & Deal Safety
- **Key Message:** Raw transcripts and generic AI summaries hide missing constraints, creating expensive downstream disputes.
- **On-Slide Bullet Points:**
  - Freelancers forget revision caps, acceptance criteria, and third-party costs—inviting scope creep
  - Property site-visit notes omit RERA/OC/Khata checks and hidden charges (parking, GST, deposits)
  - Generic chat summaries often hallucinate unstated pricing or miss spoken self-corrections
  - Client alignment breaks down when follow-up emails and WhatsApp messages lack versioned sign-off
- **Suggested Visual:** Split "Before vs. After" comparison card using the actual Shopify/Diwali freelancer sample (`90k INR`, uncapped revisions) and Whitefield 3 BHK sample (`1.35 Cr`, missing RERA/parking).
- **Speaker Notes:** Walk through the two high-stakes scenarios embedded in the product: a freelancer quoting a fixed-price Diwali launch without revision limits, and a homebuyer evaluating a ₹1.35 Cr apartment without RERA or all-in cost clarity. Explain that WhatElse focuses on what *wasn't* said just as much as what was.

### Slide 3: Solution Overview — Voice-First Studio + Deterministic Guardrails
- **Key Message:** WhatElse pairs a calm, accessible two-column workspace with Python-verified agent pipelines.
- **On-Slide Bullet Points:**
  - **Intake Without Forms:** Mic capture, > 29s client-side audio chunking, file upload (≤ 25 MB), or quick text
  - **Two-Column Studio:** Left document tabs (`Drafts & approvals`, `Overview`, `Open questions`); right `Brief coverage` ring, `Focus` switcher, & live `Analysis steps` trace
  - **Zero Jargon Trace:** Sanitizes internal LLM/token telemetry into calm user-facing progress milestones
  - **Tactile Editorial UX:** Light/Dark themes (`Warm Paper & Ink` / `Matte Obsidian`) with full keyboard & screen-reader accessibility
- **Suggested Visual:** Annotated screenshot of the two-column `Workspace.tsx` studio view highlighting the `ReadinessVisual` 5-pillar bar, `Open questions` dot, and `AgentTracePanel` rail.
- **Speaker Notes:** Point out the deliberate UX restraint: there are no upfront multi-field forms and no noisy technical logs exposed to the user. Everything revolves around helping the user see what is covered, what is missing, and what message to send next.

### Slide 4: End-to-End Architecture — Orchestrator, Subgraphs & SSE Streaming
- **Key Message:** A LangGraph parent orchestrator routes inputs to isolated domain subgraphs and streams every milestone over SSE.
- **On-Slide Bullet Points:**
  - **FastAPI + LangGraph Core:** `orchestrator.py` classifies fresh transcripts (`RouteDecision`) or routes `kn`/`en` Quick Briefs to `brief_graph`
  - **Plugin Isolation:** Each domain (`freelancer`, `real_estate`, `generic`) owns isolated schemas, prompts, tools, and subgraphs (`registry.py`)
  - **Real-Time SSE Contract:** Streams `route`, `agent_step`, `preview`, `interrupt`, `complete`, and `error` events (`sessions.py`)
  - **Persistent Checkpoints:** `AsyncPostgresSaver` + `AsyncConnectionPool` (`prepare_threshold=None`) run cleanly on Neon PgBouncer
- **Suggested Visual:** The Mermaid `flowchart TD` architecture diagram from Section 3 (simplified for slide legibility).
- **Speaker Notes:** Explain why the plugin architecture matters technically: adding a new vertical requires only a new folder under `use_cases/` and one `UseCaseSpec` registration—zero SQL migrations because domain outputs live in `sessions.structured_output` JSONB. Note the PgBouncer `prepare_threshold=None` detail as a key serverless Postgres lesson.

### Slide 5: Domain Plugins — Specialized Auditing Over Generic Summarization
- **Key Message:** Domain-specific Python tools and Critic agents ensure scores and financial metrics are computed deterministically, never guessed by an LLM.
- **On-Slide Bullet Points:**
  - **Freelancer Brief (`>= 0.75`):** Scores 5 pillars (Deliverables, Timeline, Budget, Acceptance, Boundaries) + computes `scope_creep_risk` (`high`/`medium`/`low`)
  - **Real Estate Site Visit (`>= 0.72`):** Parses Indian price units (`Cr`/`Lakh`/`k`) & sq.ft to compute exact `₹/sq.ft` + audits RERA/OC/hidden charges
  - **Universal Gap Finder (Fallback):** Evaluates 5W1H clarity signals blended 60% deterministic / 40% LLM readiness
  - **Hallucination Critic:** Cross-checks Extractor JSON against the raw transcript to strip ungrounded claims (`hallucinations_removed`)
- **Suggested Visual:** 3-column domain matrix showing each plugin's 5 pillars, deterministic Python metric (`risk_score`, `price_per_sqft_inr`, `signal_checks`), and generated outputs.
- **Speaker Notes:** Emphasize the separation of duties inside each subgraph: Agent 1 extracts only verbatim facts (fast tier), Python computes scores and `₹/sq.ft` math, Agent 2 (reasoning tier Critic) audits Agent 1 against the raw transcript and past `pgvector` briefs, and Agent 3 drafts the follow-ups.

### Slide 6: Human-in-the-Loop UX — Smart `interrupt()` & Zero-Reroute `/refine`
- **Key Message:** WhatElse only interrupts when critically underspecified and lets users resolve multiple gaps in one voice/text batch.
- **On-Slide Bullet Points:**
  - **Smart Gate:** Pauses via LangGraph `interrupt()` only when readiness `< 55%` (Freelancer) or `< 50%` (Real Estate) with `>= 2` pillars missing
  - **Per-Gap Voice Staging:** `MissingDetailCard` lets users record or type answers per gap and expand "Why?" rationale
  - **Consolidated Submission:** `ConsolidatedReviewBar` batches all answers + extra notes into one `/resume` or `/refine` call (with `Skip` option)
  - **Zero-Token Metric Refresh:** `/resume` and `/refine` lock the active route (`0ms`) and prune resolved gaps deterministically (`refresh_metrics`)
- **Suggested Visual:** UI mockup/screenshot of the `Quick Check-In` interrupt screen with 2 `MissingDetailCard`s (one with attached voice answer, one recording) above `ConsolidatedReviewBar`.
- **Speaker Notes:** Contrast this with typical AI chatbots that trap users in 5 sequential back-and-forth turns. Here, `interrupt()` fires at most once per fresh session, and follow-up `/refine` turns skip both re-classification and full LLM re-auditing to keep updates fast and inexpensive.

### Slide 7: Indic Language Intelligence & Quick Brief Engine
- **Key Message:** Built natively for Indian multilingual workflows—combining Kannada numeric normalization, script verification, and a fast compact mode.
- **On-Slide Bullet Points:**
  - **22 Scheduled Languages + English:** 11 direct Indic locales via Sarvam (`saaras:v4`, `sarvam-105b`, `bulbul:v3`) + 12 beta locales via Gemini/Groq
  - **Kannada Math & Correction Guard:** Normalizes `ಸಾವಿರ`/`ಲಕ್ಷ`/`ಕೋಟಿ` and spoken retractions (`ಅಲ್ಲ`) before LLM extraction (`kannada.py`)
  - **Automated Script Repair:** `mismatched_prose()` detects wrong-script fields and repairs up to 4 short fields via `sarvam-translate:v1`
  - **Quick Brief (`compact: true`):** Single structured call for `kn-IN`/`en-IN` with on-demand English ↔ Kannada switching & numeric-preservation checks
- **Suggested Visual:** Flow graphic showing a Kannada voice note (`"ಐವತ್ತು ಸಾವಿರ ಅಲ್ಲ, ಅರವತ್ತು ಸಾವಿರ"`) passing through `normalize_amounts()` → `₹60,000` + bilingual `English` / `ಕನ್ನಡ` summary switch.
- **Speaker Notes:** Share why Kannada required dedicated engineering: standard LLMs frequently stumble on spoken retractions ("not 50k, 60k") and Indian scale units, or drift back into English prose. Our local normalizer, `_UNSET` vague-term guard, and numeric-parity translation check keep facts faithful across languages.

### Slide 8: Trust & Closure — Versioned Snapshots & Guest Approval Links
- **Key Message:** Generated drafts become immutable, auditable snapshots that clients can approve or comment on via a 7-day link—no login required.
- **On-Slide Bullet Points:**
  - **7-State Review Lifecycle:** `draft` → `pending` → `approved` / `changes` / `revoked` / `expired` → `finalized` (`reviews.py`)
  - **Security by Design:** HMAC-SHA256 tokens live in `#review/{token}` URL fragments and `POST /api/review` bodies; only `token_hash` is stored in Postgres
  - **Single-Decision Accountability:** Guest reviewers can either approve or request changes (with required feedback) once per version
  - **Live Owner Sync & Export:** Owner UI polls every 5s while pending, supports `Create revision`, and exports finalized `.txt` files
- **Suggested Visual:** Side-by-side view of `FollowUpDraftCards.tsx` (Owner sharing box + status receipt badge) and `Review.tsx` (clean Client Review view with `Approve v1` / `Request changes`).
- **Speaker Notes:** Highlight how this bridges the "last mile" gap after AI drafting. Instead of copying text into email and losing track of edits, owners freeze a snapshot, share a 7-day link, get a timestamped decision receipt, and export the finalized copy.

### Slide 9: Production Resilience & Cost Engineering
- **Key Message:** Multi-key rotation, cross-provider fallback chains, and dual-layer caching keep WhatElse reliable and affordable on free-tier APIs.
- **On-Slide Bullet Points:**
  - **Multi-Account `KeyPool`:** Round-robin CSV key rotation with automatic `429` cooldowns, `401`/`402`/`403` exhaustion tracking, and `404` model skips
  - **Cross-Provider Cascades:**
    - LLM: Groq (`gpt-oss-20b` / `120b`) → Gemini (`gemini-flash-latest`) ↔ Sarvam (`sarvam-105b` for Indic)
    - STT: Groq Whisper ↔ Sarvam `saaras:v4` → Gemini | TTS: Sarvam / ElevenLabs → `$0` `edge-tts`
  - **Dual-Layer Caching:** Committed `demo_cache/*.json` replays (0 tokens) + SHA-256 `ResponseCache` (in-memory LRU + 7-day Postgres TTL)
  - **Live Observability:** `/api/health` exposes live pool health, cache hits, and `tokens_saved`, backed by `structlog` + LangSmith/Langfuse
- **Suggested Visual:** Provider fallback waterfall diagram alongside a sample `/api/health` JSON metric card (`providers`, `cache.tokens_saved`, `database.pgvector`).
- **Speaker Notes:** Emphasize operational pragmatism: free-tier LLM and speech keys hit rate limits under burst load. `KeyPool` + `ProviderRouter` absorb transient `429`s seamlessly, while exact-match caching and `refresh_metrics` keep repeat runs and refinements near-zero marginal cost.

### Slide 10: Data Layer, Semantic Memory & Deployment Stack
- **Key Message:** A lean, zero-Docker stack powered by FastAPI, React 19, and Neon Postgres unifies relational state, vector memory, and graph checkpoints.
- **On-Slide Bullet Points:**
  - **Single Database (`Neon Postgres`):** Stores `sessions` (JSONB outputs), `output_reviews`, `response_cache`, LangGraph checkpoints, and `knowledge_chunks`
  - **Owner-Scoped `pgvector` RAG:** 384-dim embeddings (`gemini-embedding-001` → HF `bge-small-en-v1.5`) indexed via HNSW cosine similarity
  - **Split-URL Pooling:** Pooled connections (`prepare_threshold=None`) serve traffic while unpooled `DATABASE_URL_UNPOOLED` runs idempotent DDL
  - **$0 Free-Tier Hosting:** FastAPI backend on Render (`render.yaml`) + React/Vite SPA on Cloudflare Pages (`_redirects`)
- **Suggested Visual:** Schema & deployment topology diagram showing Cloudflare Pages (React 19 + Tailwind v4) → Render (FastAPI + uv) → Neon Postgres (4 tables + LangGraph checkpoint tables).
- **Speaker Notes:** Point out that consolidating sessions, vector memory, response cache, and LangGraph state into Neon Postgres eliminates Redis/Pinecone operational sprawl and keeps deployment to two free-tier services.

### Slide 11: Gaps, Risks & Phase 2 Roadmap
- **Key Message:** Core AI, multilingual, and approval loops are production-solid; Phase 2 should target identity portability, automated frontend QA, and direct channel delivery.
- **On-Slide Bullet Points:**
  - **Identity & Sync:** Browser-bound `localStorage` workspace keys cannot sync across devices; add optional Magic Link / OAuth account linking
  - **Frontend QA Automation:** Backend has 9 `pytest` modules, but `frontend/package.json` lacks lint, typecheck, and Playwright/Vitest E2E scripts
  - **Direct Messaging:** Integrate WhatsApp Business / Resend / SMTP to send drafts and review links directly instead of manual copy-paste
  - **Operational Hardening:** Wire `purge_expired_cache()`, close TTS fallback gaps for `pa-IN`/`or-IN`, and add Redis/DB lock if scaling to multi-worker
- **Suggested Visual:** 2x2 Impact vs. Effort prioritization grid plotting Phase 2 items (Account Sync, Frontend E2E Tests, Direct Dispatch, Cache Cleanup/Multi-Worker Lock).
- **Speaker Notes:** Use this slide to proactively address technical and product Q&A. Be transparent that the capability-key model was chosen intentionally for zero-friction MVP usage, and show a clear, code-grounded path to harden multi-device access, automated frontend testing, and outbound messaging in Phase 2.

---

## Section 5: Gaps, Risks & Next-Step Recommendations

The following gaps, hardcoded constraints, documentation drifts, and Phase 2 opportunities were directly observed in the codebase:

### 1. Security, Identity & Persistence Risks
- **Browser-Locked Workspace Ownership (`ownership.py`, `client.ts`, `docs/approvals.md`):** Workspace access depends entirely on a random 64-hex key in `localStorage` (`whatelse_workspace`) and cookie. Clearing browser site data or switching devices permanently severs access to saved briefs and review-management controls; pre-upgrade sessions (`owner_hash IS NULL`) require manual DBA SQL intervention.
  - *Recommendation:* Add optional Magic Link / OAuth identity linking that merges `owner_hash` workspaces across devices.
- **In-Memory Fallback & Single-Worker Concurrency Lock (`sessions.py`, `reviews.py`):**
  - When `DATABASE_URL` is unconfigured, sessions, reviews, and checkpoints (`MemorySaver`) live in process memory and vanish on restart; `pgvector` memory and Postgres `response_cache` are inactive.
  - `app.state.active_sessions` (`sessions.py` lines 29–42) is an in-process Python `set`, so horizontal scaling across multiple FastAPI workers will not prevent concurrent stream mutations on the same `session_id` (mitigated partially in Postgres via `expected_updated_at` optimistic locking and `FOR UPDATE` in `reviews.py`).
  - *Recommendation:* Require Postgres in non-test environments and move active-run locking to a Postgres advisory lock or Redis if running > 1 Uvicorn worker.
- **Unauthenticated Guest Link Bearer Risk (`reviews.py`, `Review.tsx`):** Guest links grant 7-day (`timedelta(days=7)` hardcoded) single-decision access to anyone holding the URL fragment `#review/{token}`, without OTP, email verification, or e-signature attribution (`docs/approvals.md`).

### 2. Incomplete / Unwired Features & Language Limits
- **Unwired Cache Purge Helper (`repositories.py` line 337):** `SessionRepository.purge_expired_cache()` is implemented to delete expired rows from `response_cache`, but it is never invoked anywhere in `main.py`, an API route, or a background task.
  - *Recommendation:* Run `purge_expired_cache()` periodically or during app lifespan startup.
- **No Direct WhatsApp / Email Sending (`FollowUpDraftCards.tsx`):** Drafts and `#review/{token}` links must be manually copied or opened; there is no outbound email or WhatsApp API integration.
- **Quick Brief Scope Limit (`sessions.py` line 544, `brief.py`):** Compact Quick Brief mode only activates when both conversation and output languages are in `{"kn-IN", "en-IN"}`; other Indic languages always use the slower multi-agent subgraph.
- **Missing `edge-tts` Fallback Voices for `pa-IN` & `or-IN` (`languages.py` vs. `providers.py`):** Both `pa-IN` (Punjabi) and `or-IN` (Odia) are listed in `DIRECT` (`languages.py` lines 44–45), so `POST /api/tts` accepts them (`speech.py` line 85). However, `EDGE_VOICE_BY_LANG` (`providers.py` lines 36–56) lacks `pa`/`pa-in` and `or`/`or-in`, causing `synthesize()` to raise `RuntimeError("No matching voice available")` if `sarvam` keys are absent or exhausted.
- **Heuristic Script Detection & Audio Chunk Boundaries (`languages.py`, `audioSegments.ts`, `docs/languages.md`):** `detect()` relies on Unicode blocks plus 19 hardcoded Romanized Kannada words (`naale`, `beku`, etc.)—which can misclassify shared-script languages (e.g., Marathi vs. Hindi) or Romanized Hindi/Tamil. Client-side 29s WAV splitting has no speaker diarization and may split words across chunk boundaries. Cross-language `pgvector` retrieval quality is unbenchmarked (`docs/languages.md`).

### 3. Testing, Configuration & Documentation Drift
- **Missing Frontend Scripts & Tests (`frontend/package.json`, `AGENTS.md`):** `frontend/package.json` defines only `dev`, `build`, and `preview`—lacking `typecheck`, `lint`, and any automated frontend unit or E2E test suite (e.g., Vitest / Playwright) for `Workspace.tsx`, `Review.tsx`, and `audioSegments.ts`.
- **Environment Example & Documentation Drift:**
  - `.env.example` omits several settings supported by `config.py`, including `GROQ_FAST_MODEL`, `GROQ_REASONING_MODEL`, `GEMINI_MODEL`, `DIRECT_DATABASE_URL`, `ENABLE_DEMO_CACHE`, `ENABLE_RESPONSE_CACHE`, `RESPONSE_CACHE_TTL_SECONDS`, `CACHE_PROMPT_VERSION`, `LLM_FAST_MAX_TOKENS`, `LLM_REASONING_MAX_TOKENS`, and `DEMO_STREAM_STEP_DELAY_MS` (partially noted in `AGENTS.md`).
  - `ARCHITECTURE.md` (line 52) references Sarvam STT model `saarika:v2.5`, whereas `providers.py` (line 645) actually calls `saaras:v4`.
  - `render.yaml` specifies `OBSERVABILITY_PROVIDER: LangSmith` (capitalized; handled safely via `.lower()` in `observability.py`) and uses Render's `free` plan (cold-start latency mitigated in UI via the `wakingBackend` banner after 2s).
- **Hardcoded Provider Timeouts & Model IDs (`providers.py`, `sessions.py`):** `providers.py` hardcodes `execute_with_pool` attempts (`min(len(pool), 2)`), per-attempt timeout (`14s`), LLM timeouts (`6s` interactive / `30s` standard), Sarvam model `sarvam-105b` / `sarvam-translate:v1` / `bulbul:v3`, and fallback embeddings `gemini-embedding-001` / `BAAI/bge-small-en-v1.5`. Moving model IDs and timeouts to `Settings` would simplify future upgrades without code edits.
