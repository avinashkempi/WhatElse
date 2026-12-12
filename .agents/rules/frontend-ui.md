# Frontend UI & Agentic State Rules (`frontend/src/`)

## 1. Layout & UX Scope
- Keep WhatElse as a **voice-first, single-screen studio** (`frontend/src/pages/Workspace.tsx`) with zero upfront multi-field forms.
- Maintain two clear states:
  1. **Hero Intake Mode** (no active session): centerpiece mic button, waveform, compact text/audio bar, and Demo Mode sample triggers.
  2. **Two-Column Studio Mode** (active session): left column for structured findings, tabs, and multi-turn `/refine`; right column for `AgentTracePanel`.
- Never reintroduce unrelated legacy workflow fields (standards, lesson objectives, invoices, orders, anonymized observations).

## 2. Streaming, Interrupts & Multi-Turn Flows
- Consume `POST` SSE streams via `streamAgentEndpoint()` (`frontend/src/api/client.ts`) handling `route`, `agent_step`, `interrupt`, `complete`, and `error`.
- Always provide:
  - A **Route Override** dropdown (`switch-use-case`) so users can correct misclassifications in one action.
  - **Inline transcript editing** (`PATCH /api/sessions/{id}`) to fix STT mishearings.
  - **Interrupt clarification** (`POST /api/sessions/{id}/resume`) with voice, text, and `Skip` options.
  - **Multi-turn refinement** (`POST /api/sessions/{id}/refine`) on completed sessions.

## 3. Accessibility & Component Rules
- Use one `<main>` landmark, `<header>`, sequential headings (`<h1>` → `<h2>` → `<h3>`), and a single centralized `aria-live="polite"` status region.
- Use native `<button type="button">` for interactive actions and WAI-ARIA `role="tablist"` / `role="tab"` / `role="tabpanel"` with keyboard arrow navigation and border indicators (never color alone).
- Use `CopyButton` (`frontend/src/components/CopyButton.tsx`) for clipboard actions so sighted and screen-reader users get consistent status announcements.
