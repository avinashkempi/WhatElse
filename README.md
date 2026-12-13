# WhatElse

Voice-first, multi-agent Python workspace built with **FastAPI**, **LangGraph**, **Groq / Gemini / Sarvam**, and **Neon Postgres (`pgvector`)** (no Docker).

## Key Features

- **Voice-First Studio UI:** Single-screen intake with live waveform recording, audio clip upload, four saved examples including Kannada, tap-to-edit transcript, and a two-column workspace with an **Interactive Agent Trace Panel**.
- **Orchestrator + Plugin Use Cases (`backend/src/backend/agents/use_cases/`):**
  - `freelancer`: 3-agent subgraph (Requirement Extractor → Gap & Risk Critic with `0–100%` completeness scorer, scope-creep risk metrics & `pgvector` memory → smart `interrupt()` → WhatsApp/Email Follow-Up Strategist).
  - `real_estate`: 3-agent site-visit subgraph (Property Extractor → Due-Diligence Critic with deterministic `₹/sq.ft` price metrics & readiness scorer → Broker/Owner Follow-Up Advisor).
  - `generic`: Universal Gap Finder fallback with deterministic 5W1H clarity scoring.
- **Multi-Turn Follow-Ups (`/refine`):** Continue refining a completed session with voice or text without re-routing or redundant interruptions.
- **Multi-Account Key Pool & Fallbacks:** Comma-separated key rotation (`KeyPool`) with automatic `429` cooldowns and cross-provider fallbacks across Groq, Gemini, Sarvam, ElevenLabs, and `edge-tts`.

## Indian languages

Select **ಕನ್ನಡ · Kannada** or leave **Conversation** on auto-detect. Choose **English** under **Summary & drafts** for English documents and Kannada clarification questions. The saved Kannada example works without API keys. Live generation uses provider credits.

See [language support, verification and limits](docs/languages.md).

## Prerequisites

- Python `3.12+` and [`uv`](https://docs.astral.sh/uv/)
- Node.js `20+` and `npm`
- Neon Postgres database with `pgvector` (linked via `.neon`)

## Environment Variables

Copy `.env.example` to `.env` at the repo root and configure:

| Variable | Purpose | Required |
| :--- | :--- | :--- |
| `GROQ_API_KEYS` | Groq keys for English generation and Whisper fallback | Optional |
| `GEMINI_API_KEYS` | Google AI Studio keys for multilingual generation, fallback speech and 384-dimensional embeddings | Recommended |
| `DATABASE_URL` | Neon pooled Postgres URL (`AsyncConnectionPool` & `AsyncPostgresSaver`) | Yes (for persistence) |
| `DATABASE_URL_UNPOOLED` | Neon direct Postgres URL for `schema.sql` / `pgvector` DDL | Recommended |
| `DIRECT_DATABASE_URL` | Optional alias if `DATABASE_URL_UNPOOLED` is unset | Optional |
| `SARVAM_API_KEYS` | Sarvam keys for Indic speech, structured generation, translation and playback | Recommended for Kannada, required for translation |
| `ELEVENLABS_API_KEYS` | Comma-separated ElevenLabs keys (opt-in TTS) | Optional |
| `HF_TOKENS` | Comma-separated Hugging Face tokens (fallback embeddings) | Optional |
| `DEFAULT_TTS_PROVIDER` | TTS preference (`edge-tts`, `bulbul`/`sarvam`, or `elevenlabs`; always falls back to `edge-tts`) | Optional |
| `OBSERVABILITY_PROVIDER` | `langsmith` or `langfuse` | Optional |
| `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT` | LangSmith tracing config | Optional |
| `LANGFUSE_SECRET_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_BASE_URL` | Langfuse tracing config | Optional |
| `GROQ_FAST_MODEL`, `GROQ_REASONING_MODEL`, `GEMINI_MODEL` | Override default model IDs (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `gemini-flash-latest`) | Optional |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins (e.g. `https://whatelse-0tc.pages.dev,http://localhost:5173`) | Yes in prod |
| `VITE_API_BASE_URL` | (`frontend/`) Deployed backend URL; leave blank locally for Vite `/api` proxy | Yes in prod |

## Local Development

```bash
# Install dependencies once
cd backend && uv sync
cd ../frontend && npm install

# Start both FastAPI (:8000) and Vite (:5173)
cd .. && ./start.sh
```

Open `http://localhost:5173`.

## Verification

```bash
cd backend && uv run ruff check src tests && uv run pytest -v
cd frontend && npx tsc --noEmit --noUnusedLocals --noUnusedParameters && npm run build
```

## Free-Tier Deployment ($0/month, No Docker)

- **Backend (Render):** Use [`render.yaml`](render.yaml) (`rootDir: backend`, `pip install uv && uv sync --frozen`, `uv run uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, health check `/api/health`).
- **Frontend (Cloudflare Pages):** Root directory `frontend`, build command `npm run build`, output `dist`, env var `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`. SPA fallback is configured in [`frontend/public/_redirects`](frontend/public/_redirects).
