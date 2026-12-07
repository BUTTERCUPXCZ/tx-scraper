# Implementation Plan: Milestone 2 (database, registry, raw-bytes adapter)

Source spec: docs/13-roadmap.md (days 3–4), docs/04, docs/05, docs/06, docs/11.

## Overview
Exit gate: collect one Supreme Court decision from Lawphil and persist its original bytes, hash, source URL, fetch time and ordered blocks in SQLite. Builds the safe fetch adapter, the database with migrations, the registry seed (37 Acts, G.R. list, amendment links) and a single-document collection flow. Batch jobs, the statute parser, validation reports and the UI are later milestones.

## Architecture Decisions
- **Adapter wraps the copied client.** `ThrottledPageClient` gains a raw-response method; `get_text` stays so characterization tests keep passing. Redirects followed manually (max 5), each hop through the URL policy. Body read streamed, stopped at 20 MiB. Retry adds 408, `Retry-After` (capped) and jitter. Async `scrape()` runs the sync client via `asyncio.to_thread` behind a 1-slot semaphore.
- **URL policy:** HTTPS, host exactly `lawphil.net`, no userinfo, no explicit port, path under `/statutes/repacts/` or `/judjuris/`, `.html`. Applied to registry URLs and every redirect hop.
- **Database:** SQLAlchemy 2 + Alembic, versions as in CaseLens (`SQLAlchemy==2.1.3`, `alembic==1.20.0`). Each connection sets `foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`, `synchronous=NORMAL`. First migration creates only the tables this milestone uses: sources, law_registry, registry_links, documents, raw_artifacts, document_versions, document_sections. Job, validation, review and export tables come in their own milestones' migrations.
- **Data directory is explicit:** `TXDS_DATA_DIR` must be set; no default inside the repository (docs/03). Layout `database/tx_datasets.db`, `raw/`.
- **Raw artifacts:** content-addressed `raw/<sha[:2]>/<sha>.html`, written to a temp file then renamed; the database row is committed after the file exists (docs/02).
- **Decision blocks:** caption (title, G.R. numbers, date, doc type, ponente), body paragraphs, ruling paragraphs (marked with the copied `RulingLocator`), footnotes, opinions; ordinal is page order.
- **Identity gate:** the registry's G.R. number must be among the parsed caption numbers; otherwise nothing is persisted and the error is reported.
- **Unchanged detection:** same document + raw SHA-256 + parser version gives "unchanged", no new version.
- **No new HTTP API yet.** Seeding and single collection run from a small CLI (`python -m app.cli`); registry/collection endpoints come with the batch runner and UI.
- **Acts:** fetching works through the same adapter, but collection refuses `republic_act` with `parser_not_available` until the statute parser (milestone 4).

## Task List
See `tasks/todo.md`.

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| G.R. list not yet supplied | High: exit gate cannot run live | Gate proven with CaseLens fixture GR 180046 through a mock transport; live run once list arrives |
| DNS rebinding / private-IP checks (docs/11) not in this milestone | Med | Host is exact `lawphil.net`; resolved-address check scheduled for security milestone (days 12–13) |
| Changing the copied client breaks parity with CaseLens | Med | `get_text` untouched; 128 characterization tests must stay green |
| Unknown Lawphil behaviour (redirects, charset on statute pages) | Med | Fixture-based tests; robots.txt checked before any live run |

## Open Questions
- G.R. numbers for the decision registry (needed for the live exit-gate run).
- `git init` for this repository so the lock file and code can be committed?
