# WhatElse

Voice-first, multi-agent Python workspace built with **FastAPI**, **LangGraph**, **Groq / Gemini / Sarvam**, and **Neon Postgres (`pgvector`)** on `$0/month` free tiers (no Docker).

## Architecture

- **`backend/`** — Unified Python 3.12 (`uv`) FastAPI + LangGraph Orchestrator + plugin `use_cases/` (`freelancer`, `generic`) + `KeyPool`/`ProviderRouter` + `edge-tts`.
- **`frontend/`** — Fresh React 19 + Vite + Tailwind CSS v4 voice-first UI using Warm Paper & Ink / Matte Obsidian style tokens.
- **Database** — Neon Postgres (`super-wind-59299448`) with `pgvector` and `AsyncPostgresSaver` thread checkpointing.

## Local Development (No Docker)

1. Copy `.env.example` to `.env` (already synced and Neon-linked via `.neon`).
2. Start both backend (`:8000`) and frontend (`:5173`):
   ```bash
   ./start.sh
   ```
3. Open `http://localhost:5173`.

## Tests & Linting

```bash
cd backend && uv run ruff check src tests && uv run pytest -v
cd frontend && npx tsc --noEmit && npm run build
```

## Free-Tier Deployment ($0/month, No Docker)

### 1. Push Monorepo to GitHub
If `backend/.git` was created by `uv init`, remove it before initializing git at the repo root so both `backend/` and `frontend/` push cleanly to one repository:
```bash
rm -rf backend/.git
git init && git add . && git commit -m "Initial WhatElse release"
git remote add origin https://github.com/avinashkempi/WhatElse.git
git push -u origin main
```

### 2. Backend on Render (Free Native Python Web Service)
- Create a **Web Service** (or Blueprint via `render.yaml`) pointing to your repo with:
  - **Root Directory:** `backend`
  - **Runtime:** Python 3 (`PYTHON_VERSION=3.12.15`)
  - **Build Command:** `pip install uv && uv sync --frozen`
  - **Start Command:** `uv run uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
  - **Health Check Path:** `/api/health`
- Add your `.env` secrets (`GROQ_API_KEYS`, `GEMINI_API_KEYS`, `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `LANGCHAIN_API_KEY`, etc.) and set `CORS_ORIGINS` to your Cloudflare Pages URL (e.g. `https://whatelse.pages.dev`).

### 3. Frontend on Cloudflare Pages (Free)
- Connect the same GitHub repo in **Cloudflare Pages**:
  - **Root directory:** `frontend`
  - **Build command:** `npm run build`
  - **Build output directory:** `dist`
  - **Environment variable:** `VITE_API_BASE_URL=https://<your-render-service>.onrender.com`
