# E-Library fallback: task list
Spec: `docs/SPEC-elibrary-fallback.md`. Plan: `tasks/sources-expansion-plan.md`.
Test commands: `cd apps/backend && uv run pytest -q` · `pnpm --dir apps/desktop test` · `pnpm --dir apps/desktop build` ·
`cd apps/desktop/src-tauri && cargo test` (all: `make test`).

## Phase 1: Parsing proven on fixtures

### Task 1: E-Library fixtures + URL policy
**Description:** Save the RA 10863 E-Library page once as a fixture, with its manifest. Add the E-Library URL policy
as a pure function.
**Acceptance criteria:**
- [x] `tests/fixtures/elibrary_statutes/ra_10863_2016.html` saved in one request (original bytes), with
      `MANIFEST.txt` (URL, date, sha256) and a draft `EXPECTED.md` (sections counted independently)
- [x] `check_elibrary_url` accepts only `https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/<digits>` and
      returns it normalized
- [x] It rejects http, other hosts (including `elibrary.judiciary.gov.ph.evil.com`), ports, userinfo, query strings,
      `showdocsfriendly`, category ≠ 2, non-digit ids, `..` and `%`
**Verification:** `uv run pytest -q tests/unit/test_elibrary_url_policy.py`
**Dependencies:** None
**Files:** `app/infrastructure/scrapers/elibrary/{__init__,url_policy}.py`, `tests/unit/test_elibrary_url_policy.py`,
`tests/fixtures/elibrary_statutes/*`, `tests/characterization/test_elibrary_fixtures.py` (manifest hash check)
**Scope:** S
**Done 2026-12-08:** 28 new tests; full suite 500 passed. Independent count 315 sections, same order as Lawphil. EXPECTED.md awaits human spot-check.

### Task 2: E-Library Act parser
**Description:** `ElibraryStatuteParser` (`elibrary-statute/1`) reads `div.single_content` into `StatuteDocument`
units: caption, heading, section and attestation.
**Acceptance criteria:**
- [x] RA 10863 fixture: act number 10863, title "AN ACT MODERNIZING THE CUSTOMS AND TARIFF ADMINISTRATION", approved
      2016-05-30, 315 sections from SECTION 100 to SEC. 1805, TITLE → CHAPTER `title_path`
- [x] Inline markup (`<i>`, `<b>`) is kept as text; signature tables become one attestation unit; site menus,
      sidebar and footer are excluded
- [x] A page without the `[ REPUBLIC ACT NO. N, date ]` caption raises `StatuteLayoutError` (`unknown_layout`)
**Verification:** `uv run pytest -q tests/characterization/test_elibrary_statute_parser.py`
**Dependencies:** Task 1
**Files:** `app/infrastructure/scrapers/elibrary/statute_parser.py`,
`tests/characterization/test_elibrary_statute_parser.py`; shared unit building moved unchanged from
`lawphil/statute_parser.py` to `app/infrastructure/scrapers/statute_units.py` (Lawphil output byte-identical on all 8 fixtures)
**Scope:** M
**Done 2026-12-08:** 24 parser tests; full suite 524 passed. Found the `CHAPTER4` heading slip (added to EXPECTED.md);
headings are now per-source patterns (`LabelPatterns.heading`).

### Task 3: E-Library coverage and fidelity checks
**Description:** Independent readers of the E-Library HTML (section numbers counted from the text split at `<br>`,
and the browser-visible text of `div.single_content`) feed the existing coverage and fidelity comparisons.
**Acceptance criteria:**
- [x] On the fixture, coverage passes (315 = 315) and fidelity passes (whitespace-only normalization)
- [x] A fixture with one section removed from the parsed blocks fails coverage; one changed digit fails fidelity
- [x] The Lawphil checks and their results are unchanged
**Verification:** `uv run pytest -q tests/unit/test_validation_checks.py`
**Dependencies:** Task 2
**Files:** `app/services/validation/elibrary_checks.py` (new, independent readers), `app/services/validation/checks.py`
(comparison split out as `coverage_against` / `fidelity_against`; Lawphil results unchanged), `tests/unit/test_elibrary_checks.py`
**Scope:** S
**Done 2026-12-08:** 10 tests, including deliberately broken parsers that must be caught; full suite 534 passed.
`VALIDATOR_VERSION` stays `tx-validate/3` (no Lawphil result changes; no E-Library results exist yet). Gap: a heading
glued into a section (the `CHAPTER4` bug) changes neither numbers nor text, so only the parser tests catch it.

### Task 4: Cross-source comparison test (RA 10863)
**Description:** Parse the Lawphil and E-Library fixtures of RA 10863 and compare them section by section.
**Acceptance criteria:**
- [x] Same section labels (by number) in the same order
- [x] Each section's whitespace-normalized text is equal, or the difference is listed by section in
      `tests/fixtures/elibrary_statutes/EXPECTED.md`; an unlisted difference fails
**Verification:** `uv run pytest -q tests/characterization/test_cross_source_ra10863.py`
**Dependencies:** Task 2
**Files:** `tests/characterization/test_cross_source_ra10863.py`, `tests/fixtures/elibrary_statutes/EXPECTED.md`
**Scope:** S
**Done 2026-12-08:** 319 tests (one per section plus structure); 306/315 sections identical, 9 one-character printing
slips listed (2 on Lawphil, 7 on the E-Library). Verified the test fails on an unlisted and on a stale entry. Full suite 853 passed.

## Checkpoint 1
- [x] All backend tests pass (853, 2026-12-08)
- [x] Human spot-checks `EXPECTED.md` and the listed differences (approved 2026-12-08)

## Phase 2: Collection slice

### Task 5: URL policy injection + E-Library fetcher
**Description:** `ThrottledPageClient` takes a URL-check function (default: the Lawphil policy). `ElibraryScraper`
implements `Scraper` with its own client: 1 s spacing, 30 s timeout, 3 retries, 20 MiB limit, 5 checked redirects,
no cookies.
**Acceptance criteria:**
- [ ] Every existing Lawphil adapter and characterization test passes unchanged
- [ ] With `httpx.MockTransport`: a redirect to another host fails `url_not_allowed`; 404 → `not_found`;
      429 with `Retry-After` is retried
- [ ] A `Set-Cookie` response is not sent back: the next request has no `Cookie` header
**Verification:** `uv run pytest -q tests/unit/test_lawphil_adapter.py tests/unit/test_elibrary_adapter.py tests/characterization`
**Dependencies:** Task 1
**Files:** `app/infrastructure/scrapers/lawphil/http_client.py`, `app/infrastructure/scrapers/elibrary/adapter.py`,
`tests/unit/test_elibrary_adapter.py`
**Scope:** M

### Task 6: Migration 0008 + seed
**Description:** Add `law_registry.fallback_url` (nullable) and `document_versions.source_key` (not null, default
`lawphil`). Seed the `elibrary` source and accept an optional `fallback_url` per Act.
**Acceptance criteria:**
- [ ] Upgrading a populated database keeps all rows; existing versions read `source_key = lawphil`
- [ ] The seed adds the `elibrary` source once (idempotent) and keeps user-edited `fallback_url` on reseed
- [ ] The seed rejects a `fallback_url` on a decision, or one that fails `check_elibrary_url`
**Verification:** `uv run pytest -q tests/integration/test_migrations.py tests/integration/test_registry_seed.py`
**Dependencies:** Task 1
**Files:** `migrations/versions/0008_elibrary_fallback.py`, `app/models/{registry,documents}.py`,
`app/dto/registry_seed.py`, `app/services/registry/seed.py`, `configs/law_registry.json`
**Scope:** M

### Task 7: Fallback in collection + provenance
**Description:** `CollectDocumentService` holds one scraper per source. On `SourceNotFoundError` from Lawphil, with a
`fallback_url`, it fetches from the E-Library, extracts with the E-Library parser and checks, and stores
`source_key`. `CollectionResult` and job items carry the source used.
**Acceptance criteria:**
- [ ] Lawphil 404 + fallback → `collected`, `source_key = elibrary`, all checks pass (fake scrapers + fixture)
- [ ] Lawphil 404, no fallback → `not_found`; Lawphil 429/5xx/timeout → that error, with zero E-Library requests
- [ ] The API (`main.py`) and CLI build and close both scrapers
**Verification:** `uv run pytest -q tests/integration/test_collect_statute.py tests/integration/test_cli_jobs.py`
**Dependencies:** Tasks 3, 5, 6
**Files:** `app/services/collection/{collect_document,extraction}.py`, `app/repositories/documents.py`,
`app/main.py`, `app/cli.py`, `tests/integration/test_collect_elibrary_fallback.py`
**Scope:** M (6 files; split the wiring of `main.py`/`cli.py` into its own task if it grows)

## Checkpoint 2
- [ ] All tests pass; fresh and populated data dirs migrate
- [ ] Manual (throwaway data dir): broken Lawphil URL + RA 10863 E-Library address → collected via the CLI with
      `source_key = elibrary`
- [ ] Review with human

## Phase 3: API, export, UI, docs

### Task 8: API fields
**Description:** `RegistryEntryView`/`RegistryEntryUpdate` gain `fallback_url` (validated, Acts only). Version and
job-item views gain `source_key`.
**Acceptance criteria:**
- [ ] `PATCH /registry/{id}` sets and clears `fallback_url`; an invalid URL → 422 with the policy reason
- [ ] Document and version responses include `source_key`
**Verification:** `uv run pytest -q tests/integration/test_api_catalog.py tests/integration/test_api_jobs.py`
**Dependencies:** Task 7
**Files:** `app/dto/catalog.py`, `app/services/registry/entries.py`, `app/repositories/catalog.py`, API tests
**Scope:** M

### Task 9: Export schema 1.2
**Description:** Records gain `source_key`. The manifest lists the sources used. `SCHEMA_VERSION = "1.2"`.
**Acceptance criteria:**
- [ ] Every record has `source_key`; the manifest has `sources: [...]`; other fields are unchanged
- [ ] An E-Library version that is approved and passes its checks is exported like any other
**Verification:** `uv run pytest -q tests/unit/test_export_files.py tests/integration/test_api_exports.py`
**Dependencies:** Task 7
**Files:** `app/services/export/files.py`, `app/services/export/exports.py`, tests
**Scope:** S

### Task 10: Sources page fallback field
**Description:** Show and edit the E-Library address in the registry entry form (Acts only), with the API's error
shown when it is rejected.
**Acceptance criteria:**
- [ ] The field saves through `PATCH`, and can be cleared
- [ ] A rejected URL shows the reason; decisions do not show the field
**Verification:** `pnpm --dir apps/desktop test` (`sources.test.tsx`), `pnpm --dir apps/desktop build`
**Dependencies:** Task 8
**Files:** `src/lib/types.ts`, `src/pages/sources.tsx`, `src/pages/sources.test.tsx`
**Scope:** S

### Task 11: Source shown in source proof, scraping page and Tauri opener
**Description:** Source proof names the source and opens the address actually used. Scraping items collected from
the fallback say "from E-Library". The Tauri `open_source` also allows E-Library `showdocs` pages.
**Acceptance criteria:**
- [ ] Source proof shows "Supreme Court E-Library" for `source_key = elibrary`, and Lawphil otherwise
- [ ] `open_source` accepts only `https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/<n>/<id>`, besides Lawphil;
      the Rust tests cover the same rejection list as Task 1
**Verification:** `pnpm --dir apps/desktop test`, `cd apps/desktop/src-tauri && cargo test`
**Dependencies:** Task 8
**Files:** `src/components/source-proof.tsx` (+ test), `src/pages/scraping.tsx` (+ test), `src-tauri/src/source_link.rs`
**Scope:** M

### Task 12: Docs and spec status
**Description:** Update the contracts that changed and mark the spec implemented.
**Acceptance criteria:**
- [ ] docs/04 (second adapter), 05 (sources, `fallback_url`), 06 (columns), 07 (fields), 10 (schema 1.2),
      11 (E-Library access policy), 17 (decision row replacing "Lawphil only"), 15 (no new commands, or the new ones)
- [ ] `docs/SPEC-elibrary-fallback.md` status set to implemented
**Verification:** a reviewer reads the diff; the links resolve
**Dependencies:** Tasks 1–11
**Files:** `docs/04,05,06,07,10,11,17-*.md`, `docs/SPEC-elibrary-fallback.md`
**Scope:** S

## Checkpoint 3: Complete
- [ ] `make test` passes; the desktop build succeeds
- [ ] Every spec success criterion is met
- [ ] Review with human before the `document-types` spec
