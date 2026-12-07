# Milestone 3 task list
Test command: `cd apps/backend && uv run pytest -q`

## Phase 1: Persisted jobs

### Task 1: Job tables (migration 0002)
**Description:** `scraping_jobs`, `scraping_job_items` with docs/07 status vocabularies.
**Acceptance criteria:**
- [x] Upgrade from 0001 and from empty both reach 0002; schema matches models
- [x] Unique job/registry pair, FK restrict, status CHECKs enforced
**Verification:** integration tests
**Dependencies:** None
**Files:** `app/models/jobs.py`, `app/models/vocabulary.py`, `migrations/versions/0002_*.py`, `tests/integration/test_migrations.py`
**Scope:** S

### Task 2: Create a job
**Description:** `JobRepository` + `ScrapingJobService.create_job(registry_ids)`.
**Acceptance criteria:**
- [x] Job and all items stored `queued` in one transaction
- [x] Empty list, duplicate IDs, unknown or disabled entries rejected with typed errors; nothing written
- [x] Second job while one is queued/running rejected (`job_active`)
**Verification:** integration tests
**Dependencies:** Task 1
**Files:** `app/repositories/jobs.py`, `app/services/scraping/jobs.py`, `app/exceptions/jobs.py`, `tests/integration/test_jobs.py`
**Scope:** M

### Task 3: Run a job
**Description:** `run_job(job_id)`: sequential items, per-item commits, cooperative cancel, final status, derived progress.
**Acceptance criteria:**
- [x] 5 fixture decisions: each item collected/unchanged/failed with code, job status per rules; progress and success count correct
- [x] Cancel requested after item 1: item 1 kept, rest `cancelled`, job `cancelled`
- [x] Unexpected exception: item `failed` (`internal_error`), job `failed`, rest `cancelled`
**Verification:** integration tests (mock transport)
**Dependencies:** Task 2
**Files:** `app/services/scraping/jobs.py`, `app/repositories/jobs.py`, `tests/integration/test_jobs.py`
**Scope:** M

### Checkpoint: after Tasks 1–3
- [x] All tests pass (289); 13/13 job-logic mutations caught
- [ ] Review with human

## Phase 2: Recovery and CLI

### Task 4: Recovery and retry
**Description:** Startup recovery (interrupted marking, raw reconciliation) and retry-as-new-job.
**Acceptance criteria:**
- [x] Job left `running` with a `running` item → job and unfinished items `interrupted`; finished items unchanged
- [x] Orphan hash-named file and `.tmp-*` file removed; referenced file kept
- [x] Retry creates a job for failed/cancelled/interrupted items only; refused when none or a job is active
**Verification:** integration tests (simulated crash)
**Dependencies:** Task 3
**Files:** `app/services/scraping/recovery.py`, `app/infrastructure/storage/raw_store.py`, `app/services/scraping/jobs.py`, tests
**Scope:** M

### Task 5: CLI
**Description:** `batch <identifier>...`, `jobs [job_id]`, `cancel <job_id>`, `retry <job_id>`, `recover`.
**Acceptance criteria:**
- [x] Commands work end to end on a fresh data dir with an injected scraper
- [x] Errors print a code and exit non-zero
**Verification:** integration tests; one manual run
**Dependencies:** Tasks 2–4
**Files:** `app/cli.py`, `tests/integration/test_cli_jobs.py`
**Scope:** S

### Checkpoint: after Tasks 4–5 (exit gate)
- [x] All tests pass (304); 12/12 recovery/CLI mutations caught; kill -9 → recover → retry and cross-terminal cancel demonstrated offline
- [ ] Review with human

## Moved to the UI milestone (decided 2026-12-06)
Local API foundations (bearer token, error envelope, pagination) and job routes + in-process runner: built with the desktop UI, which is their first consumer.

### Checkpoint: complete
- [ ] Code review (skill + mutation experiments); docs updated; human review
