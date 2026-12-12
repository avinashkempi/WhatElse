# WhatElse Style Guide

All styling lives in [`frontend/src/index.css`](../../frontend/src/index.css) and [`frontend/index.html`](../../frontend/index.html). Never hardcode hex colors inside React components—always reference semantic CSS custom properties (`var(--...)`).

---

## 1. Dual-Theme Color Tokens

### Light Mode — Warm Paper & Ink (`:root`)
- `--bg-canvas`: `#FAF9F6` (page background, never pure `#FFFFFF`)
- `--bg-surface`: `#F2F0EB` (muted sub-panels, metadata chips)
- `--bg-elevated`: `#FFFFFF` (primary panels & inputs)
- `--text-primary`: `#1A1A19`
- `--text-muted`: `#6E6E6A`
- `--border-subtle`: `rgba(26, 26, 25, 0.10)`
- `--border-strong`: `rgba(26, 26, 25, 0.22)`
- `--accent`: `#1A1A19`, `--accent-hover`: `#2E2E2C`, `--accent-fg`: `#FAF9F6`

### Dark Mode — Matte Obsidian (`.dark`)
- `--bg-canvas`: `#111110` (never pure `#000000` or blue-slate)
- `--bg-surface`: `#1A1A18`
- `--bg-elevated`: `#222220`
- `--text-primary`: `#EDEDEC`
- `--text-muted`: `#8E8E8A`
- `--border-subtle`: `rgba(255, 255, 255, 0.10)`
- `--border-strong`: `rgba(255, 255, 255, 0.22)`
- `--accent`: `#EDEDEC`, `--accent-hover`: `#D6D6D2`, `--accent-fg`: `#111110`

### Semantic Status Tokens (Status dots, badges & alerts only)
- `--status-success`: `#15803D` (light) / `#4ADE80` (dark)
- `--status-warning`: `#B45309` (light) / `#FBBF24` (dark)
- `--status-danger`: `#B91C1C` (light) / `#F87171` (dark)
- `--status-info`: `#1D4ED8` (light) / `#60A5FA` (dark)

---

## 2. Typography & Scale
- **Editorial Headings (`.font-editorial`):** `'Instrument Serif', Georgia, Cambria, serif` with `tracking-tight` (`-0.02em`).
- **UI Body (`body` / `--font-sans`):** `'Plus Jakarta Sans', system-ui, sans-serif`.
- **Metadata, Badges, Timings & Scores (`.font-mono`):** `'JetBrains Mono', monospace`, typically `text-[10px]` or `text-[11px]` `uppercase tracking-widest` for micro-labels.

---

## 3. Surface, Motion & Theme Persistence Rules
- **Surfaces:** Use `.panel` (`1px solid var(--border-subtle)`, `border-radius: 2px` / `rounded-sm`, `var(--bg-elevated)`) and hairline `divide-y` / `divide-x` over drop-shadow card soup.
- **Studio Intake Texture:** Apply `.studio-grid` (24px subtle rule grid) on the centerpiece voice intake deck.
- **Tactile & Streaming Motion:** Use `.tactile-press` (`150ms` transitions + `translateY(1px)` active press), `.mic-pulse-ring` + `.eq-bar` for active recording, and `.api-beam` for live SSE streaming (respecting `prefers-reduced-motion: no-preference`).
- **Dark Mode FOUC Prevention:** Keep the inline `<script>` in `frontend/index.html` reading `localStorage.getItem('whatelse_theme')` and toggling `.dark` on `<html>` before paint.
- **Banned Patterns:** No neon/AI gradients, no glowing orbs, no icon-in-colored-circle marketing cards, and no placeholder copy (`Lorem ipsum`, `Acme Corp`).
