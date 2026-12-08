# Implementation Plan: Sources expansion (E-Library fallback, then BOC, FDA and PNTR documents)

Source spec: `docs/SPEC-elibrary-fallback.md` (approved 2026-12-08) for Part 1. Part 2 modules each need their own
spec before any task list is written.
Task list for Part 1: `tasks/elibrary-fallback-todo.md`. (`tasks/plan.md` and `tasks/todo.md` belong to Milestone 2
and are left untouched.)

## Overview
The project owner wants the dataset to reach past the 37 Lawphil Acts, toward the rules that apply to importing one
product family (coffee). That is several separate capabilities, each with its own source, format and access policy.
- **Part 1** is the approved first slice: the Supreme Court E-Library as a fallback source for Republic Acts.
- **Part 2** maps the remaining requested documents to modules in dependency order. They are not implemented here.

## Capability map

| Module id | Responsibility | Depends on | Status |
|---|---|---|---|
| `elibrary-fallback` | E-Library fetcher, Act parser and checks; `fallback_url` per Act; `source_key` provenance; export schema 1.2 | — | spec approved; tasks below |
| `document-types` | New document types and relationships: `customs_administrative_order`, `fda_administrative_order`, `agency_guideline`, `pntr_entry`; `implements`, `annex_of`, `references` | `elibrary-fallback` (`source_key`) | needs spec |
| `document-import` | Import a file you downloaded (PDF or saved HTML) with its official URL. Keep the bytes and hash, extract text, run checks, review, export. Covers annexes as separate linked documents | `document-types` | needs spec |
| `boc-guidelines-page` | Fetch one fixed BOC web page (customs.gov.ph) through an adapter with its own URL policy and parser | `document-types` | needs spec + access check |
| `pntr-entries` | Fetch a curated list of PNTR (Philippine National Trade Repository) entries for the coffee products, and register the issuances each entry links to as candidates for review | `document-types`, `document-import` | needs spec + access check |
| `fda-product-rules` | FDA registration and labelling issuances referenced by the PNTR or FDA entries, via import or adapter | `pntr-entries`, `document-import` | needs spec |

Build order: `elibrary-fallback` → `document-types` → `document-import` → `boc-guidelines-page` → `pntr-entries` →
`fda-product-rules`. Arrows point one way; no cycles.

### Where each requested item lands

| Requested item | Module | Notes |
|---|---|---|
| RA 10863 — CMTA ("use your existing copy") | already done | Collected from Lawphil, 315 sections, all checks pass, approved, in the Dec 6 export. Nothing to do. |
| BOC CAO No. 09-2020 with annexes and amendments | `document-import` | A PDF. The E-Library's administrative register ends at 2019, so it is not a fallback here. A person picks which amendments apply and links them (`amends`); nothing is detected automatically (docs/05). |
| BOC Guidelines on Importation (webpage) | `boc-guidelines-page` | One fixed URL, no crawling. Needs the URL (the link in your message did not come through) and a check of customs.gov.ph access. |
| PNTR coffee entries and their linked issuances | `pntr-entries` | Candidate AHTN headings to verify on PNTR: 0901.21/0901.22 (roasted coffee), 2101.11 (instant coffee/extracts), 2101.12 (coffee preparations/mixes). Bounded: only entries you confirm, plus the issuances they link to, each reviewed before collection. No site search loop. |
| FDA AO No. 2020-0017 with annexes, plus later food-importer issuances | `document-import` | A PDF. You choose the "later issuances that apply" and they are linked; the app does not decide applicability. |
| FDA registration and labelling issuances for the products | `fda-product-rules` | Its list comes from the references found in the PNTR and FDA documents, so it comes last. |

## Architecture decisions (Part 1)
- **Fallback, not a second primary.** Lawphil is tried first. The E-Library is fetched only on `not_found` with a
  `fallback_url` present. Keeps load and behaviour predictable, and matches the owner's decision.
- **Per-source policy injected into the shared HTTP client.** `ThrottledPageClient` takes a URL-check function
  (default: the Lawphil policy, so no behaviour change). Each source gets its own client instance, so its throttle
  is independent. No new HTTP library.
- **Separate E-Library parser and independent readers.** The markup differs (sections split by `<br>` inside one
  `div`, not `<p>`), so the Lawphil parser is not bent to fit. The output keeps the same unit kinds, so blocks,
  review and export need no change.
- **Provenance as a column.** `document_versions.source_key` is explicit, rather than inferred from the URL host,
  and existing rows are backfilled `lawphil`. One migration (0008), additive only.
- **The cross-source test is the main safety net.** The RA 10863 fixtures from both sites must give the same
  section labels and texts, apart from named differences.

## Task list (Part 1: `elibrary-fallback`)
Full criteria in `tasks/elibrary-fallback-todo.md`.

### Phase 1: Parsing proven on fixtures (highest risk first)
- [ ] Task 1: E-Library fixtures + URL policy
- [ ] Task 2: E-Library Act parser
- [ ] Task 3: E-Library coverage and fidelity checks
- [ ] Task 4: Cross-source comparison test (RA 10863)

### Checkpoint 1
- [ ] All backend tests pass; the RA 10863 E-Library fixture parses to 315 sections, SECTION 100 … SEC. 1805
- [ ] Human spot-checks the fixture `EXPECTED.md` and the listed cross-source differences

### Phase 2: Collection slice
- [ ] Task 5: URL policy injection + E-Library fetcher
- [ ] Task 6: Migration 0008 + seed (`elibrary` source, `fallback_url`)
- [ ] Task 7: Fallback in collection + provenance

### Checkpoint 2
- [ ] All tests pass; fresh and existing data dirs migrate (existing versions read `lawphil`)
- [ ] Manual: in a throwaway data dir, an entry with a broken Lawphil URL and the RA 10863 E-Library address is
      collected via the CLI with `source_key = elibrary` (2 live requests)
- [ ] Review with human

### Phase 3: API, export, UI, docs
- [ ] Task 8: API fields (`fallback_url`, `source_key`)
- [ ] Task 9: Export schema 1.2
- [ ] Task 10: Sources page fallback field
- [ ] Task 11: Source shown in source proof, scraping page and Tauri opener
- [ ] Task 12: Docs and spec status

### Checkpoint 3: Complete
- [ ] `make test` passes (backend, desktop, Rust); `pnpm --dir apps/desktop build` succeeds
- [ ] Every success criterion in the spec is met; the spec status is set to implemented
- [ ] Review with human before starting `document-types`

## Parallelization
- Tasks 2–4 (parsing) and Task 5 (fetcher) touch different files and can run in parallel.
- Task 6 (migration) must land before Task 7.
- Tasks 10 and 11 can run in parallel once Task 8 has fixed the API fields.

## Risks and mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| E-Library markup differs between eras (older Acts, inline tables) | High | Quarantine unknown layouts; add an older-Act fixture when the first real fallback entry appears; parser version bump on change |
| Text differs between Lawphil and E-Library (typography, typos) | Med | Name every difference in `EXPECTED.md`; fidelity compares each page to itself, not across sites |
| Site blocks or rate-limits automated requests | Med | 1 req/s, own throttle, honour `Retry-After`; a failure is reported, never bypassed (AGENTS.md) |
| httpx keeps cookies by default | Low | Build the client so it neither stores nor sends cookies; a test asserts no `Cookie` header |
| Migration on a user's real database | Med | Additive columns only; the existing backup-before-migrate rule; migration test on a populated database |
| Part 2 grows into crawling (PNTR links, "later issuances") | High | Every Part 2 module is bounded to listed URLs and human-chosen links, with its own spec and access check first |

## Open questions (for Part 2, not blocking Part 1)
1. The links for "Download BOC PDF", "Open BOC guidelines", "Open PNTR", "Open FDA order" and "Open FDA Philippines"
   did not come through. Please paste the URLs.
2. PDF text extraction needs a new dependency (candidate: `pypdf`, pure Python). Scanned PDFs without a text layer
   would be quarantined, not OCR'd. Is that acceptable?
3. Which exact coffee products count as the "first product family"? The headings above are candidates to verify.
