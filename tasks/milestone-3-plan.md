# Implementation Plan: Milestone 3 (batch runner, retry, progress)

Source spec: docs/13-roadmap.md (days 5–6), docs/02 (execution model, failure handling), docs/06, docs/07 (job lifecycle, routes), docs/16 (recovery).
Tasks: `tasks/milestone-3-todo.md`. (Milestone 2 files `tasks/plan.md` / `tasks/todo.md` are left as they are; they still hold its human-review boxes.)

## Overview
Exit gate: a persisted batch job that can be cancelled and that recovers after a crash. Several registry entries are collected one after another as one job. Every item's state is in SQLite before work starts, each item commits on its own, cancellation is honoured between items, and on startup jobs left running are marked interrupted, orphan raw files are reconciled and unfinished items can be retried as a new job.

## Architecture Decisions
- **Migration 0002** adds `scraping_jobs` and `scraping_job_items` exactly as docs/06, plus `created_at` and per-item `started_at`/`finished_at`. Status vocabularies from docs/07 as CHECK constraints.
- **One runner, one active job.** Creating a job while another is queued/running is refused (`job_active`, HTTP 409 later). Items run sequentially in registry order chosen by the caller; the Lawphil adapter already keeps one request in flight, ≥1 s apart.
- **Persist first.** Job + all items are written as `queued` in one transaction before anything runs. Each item: `running` (attempt_count + 1) committed, collect, then terminal state committed. Counts are always derived from item rows, never stored twice.
- **Cancellation** is a `cancel_requested` flag in the database, checked before each item. The item in progress finishes; the rest become `cancelled`. Works across processes (CLI cancel while a runner is going).
- **Outcomes.** `collected` / `unchanged` from the collection result; a `CollectionError` marks the item `failed` with its safe code (quarantine arrives with validation in milestone 4). An unexpected exception (e.g. disk full) marks the item `failed` (`internal_error`), stops the job as `failed` and cancels the remaining items: no further writes after an unknown fault (docs/16).
- **Final job status:** all collected/unchanged → `completed`; cancel requested → `cancelled`; some failed → `partial_failed`; all failed → `failed`.
- **Retry** creates a new job for a job's `failed`, `cancelled` and `interrupted` items; never reruns automatically.
- **Recovery** (`python -m app.cli recover`, later also at API startup): jobs `queued`/`running` → `interrupted`, their unfinished items → `interrupted`; then raw reconciliation: leftover `.tmp-*` files are deleted; complete files with no `raw_artifacts` row (crash between file write and commit) are deleted only after the database check; referenced files are never touched. Content-addressed files can be re-fetched, so this loses nothing collected.
- **Progress** = terminal items / total, plus a separate success count (docs/07).
- **Interface for now: CLI** (`batch`, `jobs`, `cancel`, `retry`, `recover`). The REST routes, bearer-token auth and background runner inside FastAPI come with the UI milestone. SSE stays with the UI milestone (polling is the spec'd fallback).

## Task List
See `tasks/milestone-3-todo.md`.

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Crash between raw file write and DB commit | Med | Recovery deletes only unreferenced, hash-named files after the DB check; tested |
| Two processes start jobs at once (CLI + API) | Low (single user) | Active-job check and job creation in one `BEGIN IMMEDIATE` transaction |
| Blocking DB calls on the event loop | Low | Short transactions only; network fetch already in a worker thread |
| Long batch blocks the CLI | Low | `cancel` from a second terminal; flag checked before each item |
| No live G.R. list yet | Med | Batch exit gate proven offline with 5 saved decisions (GR 148263, 173931, 180046, 183905, 211972) |

## Decisions (2026-12-06)
- Scope: Phases 1–2 (CLI). REST API, auth and in-process runner move to the UI milestone.
- Orphan raw files: deleted after the database check, as docs/02 says.
