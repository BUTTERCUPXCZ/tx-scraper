# Milestone 2 task list
Test command: `cd apps/backend && uv run pytest -q`

## Phase 1: Safe fetching

### Task 1: URL policy
**Description:** Pure function that accepts only Lawphil statute and decision URLs.
**Acceptance criteria:**
- [x] Accepts `https://lawphil.net/statutes/repacts/...html` and `https://lawphil.net/judjuris/...html`
- [x] Rejects http, other hosts (incl. `lawphil.net.evil.com`), userinfo, explicit ports, IP literals, other paths
**Verification:** unit tests pass
**Dependencies:** None
**Files:** `app/infrastructure/scrapers/lawphil/url_policy.py`, `tests/unit/test_url_policy.py`
**Scope:** S

### Task 2: Raw-bytes fetch with redirect, size and retry rules
**Description:** Add `get_raw(url) -> ScrapeResult` to the copied client and an async `LawphilScraper.scrape()` adapter (docs/04 contract).
**Acceptance criteria:**
- [x] Returns original bytes, final URL, status, content type; 404 → typed not-found error
- [x] Each redirect hop validated by Task 1; >5 hops or a disallowed hop fails; body over 20 MiB fails
- [x] Retries 408/429/5xx/transport errors (max 3) honouring `Retry-After` with jitter; 1 s minimum spacing kept
**Verification:** unit tests with `httpx.MockTransport` and fake clock/sleep; 128 characterization tests still pass
**Dependencies:** Task 1
**Files:** `lawphil/http_client.py`, `lawphil/adapter.py`, `app/interfaces/scraper.py`, `tests/unit/test_lawphil_adapter.py`
**Scope:** M

### Checkpoint: after Tasks 1–2
- [x] All tests pass (174)
- [ ] Review with human

## Phase 2: Persistence

### Task 3: Database engine, settings and first migration
**Description:** Explicit data-dir settings, SQLite engine with required pragmas, ORM models and Alembic migration 0001 for the 7 tables of this milestone.
**Acceptance criteria:**
- [x] `alembic upgrade head` on an empty data dir creates the tables; pragmas verified on a live connection
- [x] Constraints from docs/06 enforced (unique keys, FK restrict, category/document_type checks)
- [x] Missing `TXDS_DATA_DIR` fails with a clear error
**Verification:** integration tests on a temp directory
**Dependencies:** None
**Files:** `app/config/settings.py`, `app/infrastructure/database/{engine,models}.py`, `migrations/` + `alembic.ini`, `tests/integration/test_migrations.py`
**Scope:** M

### Task 4: Registry seed
**Description:** `configs/law_registry.json` (37 Acts, decisions list empty until supplied) and `configs/amendment_links.json`; Pydantic-validated, idempotent seed via `python -m app.cli seed`.
**Acceptance criteria:**
- [x] Seeding twice gives 37 entries and 16 links, no duplicates
- [x] User changes (URL, enabled, priority, link verified) survive reseeding
- [x] Invalid URL, unknown category or link to an unknown Act rejects the whole seed
**Verification:** integration tests
**Dependencies:** Tasks 1, 3
**Files:** `configs/*.json`, `app/dto/registry_seed.py`, `app/repositories/registry.py`, `app/services/registry_seed.py`, `app/cli.py`, tests
**Scope:** M

### Checkpoint: after Tasks 3–4
- [x] All tests pass (215); fresh data dir migrates and seeds (CLI run)
- [ ] Review with human

## Phase 3: Exit gate

### Task 5: Raw artifact store
**Description:** Content-addressed atomic file store.
**Acceptance criteria:**
- [x] Writes via temp file + rename; same bytes stored once; path never leaves `raw/`
- [x] Returns sha256, relative path, size
**Verification:** unit tests on temp dir
**Dependencies:** Task 3
**Files:** `app/infrastructure/storage/raw_store.py`, `tests/unit/test_raw_store.py`
**Scope:** S

### Task 6: Collect one decision
**Description:** `CollectDocumentService` + `python -m app.cli collect <identifier>` (e.g. "G.R. No. 180046"): fetch → identity → store raw → parse → map blocks → persist document/version/sections in one transaction.
**Acceptance criteria:**
- [x] Fixture GR 180046 collected: raw bytes byte-identical, SHA-256, source URL, fetched_at, ordered caption/body/ruling/footnote/opinion blocks stored
- [x] Second collection of same bytes reports `unchanged`, no new version
- [x] Wrong G.R. number, disallowed redirect or `republic_act` entry persists nothing and returns a typed error
**Verification:** integration test through mock transport; manual live run once G.R. list exists (not done yet)
**Dependencies:** Tasks 2, 4, 5
**Files:** `app/services/collection/collect_document.py`, `app/services/collection/decision_blocks.py`, `app/repositories/documents.py`, `app/cli.py`, `tests/integration/test_collect_decision.py`
**Scope:** M

### Checkpoint: complete
- [x] All tests pass (270); exit gate met offline on fixture GR 180046
- [x] Code review (code-review-and-quality skill): independent reviewer + 19 mutation experiments (2 survivors fixed with tests). Required findings fixed: Retry-After > 60 s now stops (`rate_limited`) instead of retrying early; corrupt gzip body is a ScrapeError. Consider items fixed: services typed to interfaces (`CaseParser`, `RawStore`), `[^N]` marker convention documented, HTTP client closed. Deferred: resolved-address/DNS-rebinding check (security milestone)
- [x] docs updated where contracts changed (04, 06, 08, 11, 15)
- [ ] Human review
