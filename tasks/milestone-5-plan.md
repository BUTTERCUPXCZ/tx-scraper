# Implementation Plan: Milestone 5 (local API + Tauri dashboard)

Source spec: docs/13 (days 9–10), docs/07 (API), docs/09 (UI), docs/11 (security), docs/15 (setup), docs/03 (layout).
Exit gate: the UI operates through the local API (bearer token, 127.0.0.1 only).
Also lands here (moved from M3): bearer auth, error envelope, pagination, job routes, in-process runner.

## UI decisions from the user (2026-12-06)
- Components: shadcn/ui only (no other component library).
- Theme: shadcn preset `b7Br7G7Ci`, applied with `pnpm dlx shadcn@latest apply --preset b7Br7G7Ci` (shadcn 4.24.1)
  right after the desktop scaffold; theme and font come from the preset, not hand-written CSS.
- Stack per docs/09: React 19, TypeScript, Vite, Tailwind (shadcn), TanStack Query + Router, pnpm workspace.

## Architecture
- **Backend API** (`app/controllers/*`, FastAPI routers under `/api/v1`): controllers orchestrate HTTP only and call
  the existing services; Pydantic response DTOs, never ORM rows. Token from `TXDS_API_TOKEN` (required, ≥32 chars),
  constant-time compare, never logged; `/health` stays open. Errors `{code, message, details, request_id}`;
  `limit` 1–200 (default 50), `offset` ≥ 0, stable order. Strict CORS: only the Tauri origins.
- **Runner in the API process:** FastAPI lifespan takes the runner lock, runs recovery, then one asyncio worker runs
  queued jobs one at a time. POST /scraping/jobs → 202; 409 while a job is active. CLI `batch` while the app runs
  gets `runner_busy` (lock already exists).
- **Progress:** UI polls persisted job state (docs/07 allows polling as SSE fallback); SSE endpoint proposed for
  a later milestone (question below).
- **Tauri shell (Rust, minimal):** generates the per-launch token, picks a free 127.0.0.1 port, starts the backend
  child with token + data dir in its environment, waits for an authenticated readiness check, hands port + token to
  the webview through one narrow command, stops the child gracefully on exit (asks first if a job is running).
  Data dir = Tauri app-local-data. Dev mode starts the backend with `uv run`; the PyInstaller sidecar is day 14.
- **No duplicate logic:** all data through the API; the frontend renders text only (never innerHTML).

## Phases
Phase 1 — API (backend only)
1. Foundations: auth dependency, error envelope + request_id, pagination params, CORS, settings for token. (M)
2. Read routes: registry (list/filter), sources (list), documents, versions, sections, safe raw text preview,
   validations, dashboard summary. (M)
3. Write routes: registry create + PATCH (enabled/URL/priority, URL re-validated by the URL policy); jobs create/list/
   get/items/cancel/retry with the lifespan runner and recovery. (M)
Checkpoint: API tests (TestClient) incl. 401/404/409/422 paths; mutation experiments; your review.

Phase 2 — Desktop shell
4. `apps/desktop` scaffold (Vite + React 19 + TS), pnpm workspace, shadcn init, **apply preset b7Br7G7Ci**,
   TanStack Query/Router, API client with bearer header. (M)
5. Tauri 2 shell: launcher, token, port, readiness, startup/error screen, graceful shutdown, minimal capabilities,
   CSP to the local backend only. (M)
Checkpoint: app starts, shows the startup screen then an empty dashboard with your theme; your review.

Phase 3 — Pages (shadcn components)
6. Dashboard: coverage and quality counts, recent jobs. (S)
7. Sources: registry table with filters (type, category, priority), enabled toggle, add/edit target, links listed. (M)
8. Scraping: select entries, start batch, live progress, per-item status, cancel (confirm) / retry. (M)
9. Datasets: paginated search, version selector, ordered sections, safe raw text preview. (M)
Checkpoint (exit gate): every page works through the API; loading/empty/error/disconnected states; keyboard and
labels; vitest component tests; your review.

Later milestones: Validation (approve/reject) and Exports pages (M6), Settings + security hardening (M7).

## Risks
| Risk | Mitigation |
|---|---|
| Preset changes files beyond theme/font | Run on the fresh scaffold, review its diff before building pages |
| Starting a batch from the UI hits live lawphil.net | Only on your click; same 1 req/s adapter; offline tests use the fake Lawphil |
| Token leak | Env only, never in URL/logs; tests assert 401 everywhere but /health |
| Two backends on one database | Runner lock refuses the second runner |

## Decisions (2026-12-06)
- Scope: 3 phases as planned; pause after each.
- Progress: polling now; SSE in a later milestone.
- Exit-gate demo: offline (fixture data); live batches only when the user starts them.

## Progress
- Phase 1 done (2026-12-06): API foundations (token, envelope, request id, pagination, CORS, docs endpoints off), job routes + in-process runner, registry/documents/versions/dashboard routes, registry create/edit. 419 tests; 21/21 API mutations caught after adding 2 tests and deleting 2 redundant checks; real uvicorn smoke test passed.
- Phase 2 done (2026-12-06): apps/desktop (Tauri 2, React 19, Vite 8, TS 6) in a pnpm workspace; shadcn preset b7Br7G7Ci; TanStack Query + Router; API client with bearer token and error envelope; startup gate; Rust launcher (token, port, uv child, SIGTERM + grace, Linux parent-death signal); CSP, core:default only. Tests: vitest 8, cargo 3. Live check: app started, webview reached /health, shell rendered; backend shut down cleanly after the shell was killed.
- Phase 3 done (2026-12-06): Dashboard (coverage tiles, recent jobs), Sources (filters, enabled switch, add/edit dialog with backend validation messages, amendment links), Scraping (pick entries, start, 1 s polling while active, per-item problems, cancel behind confirmation, retry unfinished), Datasets (search, version picker defaulting to current or newest quarantined, ordered sections, checks, raw source as plain text in 20 000-character windows). Loading/empty/error/disconnected states shared. vitest 23 (9/9 UI mutations caught). Offline demo: 8 saved Acts collected through the real job service with the fake Lawphil (6 collected, 1 quarantined, 1 failed), app pointed at it with XDG_DATA_HOME; dashboard verified live.
