# Implementation Plan: Milestone 4 (statute parser and validation)

Source spec: docs/13 (days 7–8), docs/04 (statute parsing rules), docs/08 (checks), docs/12 (fixtures), docs/06 (validation_results).
Exit gate: collect RA 10863; fixture fidelity and quarantine tests for Acts and decisions.

## Overview
Acts become collectable. A new statute parser turns a Lawphil Act page into ordered `section` / `annex` / `table` blocks with their Title → Chapter → Article hierarchy. Every collected version (Act or decision) then runs the docs/08 checks; results are stored in `validation_results`, and a version that fails a blocking check is quarantined instead of becoming current.

## Architecture Decisions
- **Fixtures first, offline afterwards.** 8 Act pages (eras: RA 3720, 6969, 8424, 9165, 10863, 12066; large: also 8293, 7394) are downloaded once, after checking robots.txt, at 1 request/s with the existing adapter (URL policy, size cap). Saved with a MANIFEST (URL, date, SHA-256). Tests never touch the network.
- **Parser is pure** (`bytes/str → StatuteDocument`), in `app/infrastructure/scrapers/lawphil/statute_parser.py`, own version `lawphil-statute/1`. It does not guess: a page that matches no known era layout raises `UnknownLayout` → quarantine.
- **Amending Acts:** text after "is hereby amended to read as follows" stays inside the amending section (docs/04).
- **Repeated labels** get ordinal + hierarchy; never merged. Gap checks per chapter (warnings).
- **Only Lawphil chrome stripped** (navigation, footer, watermark), never legal wording.
- **Validation** = small check classes behind one `VersionValidator`; each returns `outcome` (pass/fail/warn/not_checked), `severity` (block/quarantine/review) and evidence. `fidelity` uses a second, independent text extraction of the source page (plain DOM text minus chrome), normalized only for whitespace, and compares it with `full_text`; for decisions the `[^N]` markers are removed first.
- **Coverage** uses a second, independent section counter (regex over plain text for `SEC./Section N.` headings outside quoted amendments) against parser output.
- **Quarantine semantics (decided):** version + blocks + results are stored (evidence kept), item status `quarantined`, but `documents.current_version_id` is NOT moved.
- **Migration 0003:** `validation_results` per docs/06 (+ `document_versions.quality_status` pending/pass/fail).

## Task List (S/M each)
Phase 0 — fixtures (needs approval: network)
1. robots.txt check; download 8 Acts via adapter at 1/s; MANIFEST + hashes. (S)
2. Inspect eras; write `EXPECTED.md`: section count, first/last label per large Act, from an independent count; you spot-check. (M)
Checkpoint: fixtures + expectations reviewed by you.

Phase 1 — statute parser
3. Layout detection + identity (exact "Republic Act No. N"), title, approval date, signatories. (M)
4. Sections with hierarchy, ordinal labels, quoted-amendment containment, tables, annexes. (M)
5. Era characterization tests (6 eras) + gold tests (5 large Acts). (M)
Checkpoint: all fixtures parse; gold counts match.

Phase 2 — validation and quarantine
6. Migration 0003 + `validation_results` repository. (S)
7. Checks: identity, integrity, layout, extraction, decision_structure, coverage, fidelity, metadata. (M)
8. Wire into `CollectDocumentService` for both types: Acts collectable; quarantine path; job item `quarantined`. (M)
9. Exit gate: `batch "RA 10863"` offline collects and passes; corrupted/altered fixtures (truncated section, dropped footnote, wrong RA number, unknown layout) quarantine. (M)
Checkpoint: complete — mutation experiments, independent review, docs updated, human review.

## Risks
| Risk | Mitigation |
|---|---|
| Era layouts more varied than 6 fixtures | Unknown layout quarantines, never guessed; add fixtures as found |
| Gold counts wrong if derived by same logic as parser | Independent counter + your spot-check |
| Huge Acts (RA 8424, 10863) slow fidelity diff | Compare hashes first, diff only on mismatch |
| robots.txt disallows | Stop, report; no fixture download |

## Carried over
- M3 independent code review not yet run (M3 checkpoints still need your review).

## Decisions (2026-12-06)
- Fixtures: download the 8 Act pages once (robots.txt first, 1 req/s, existing adapter).
- Quarantine: version, blocks and evidence stored; not made current; item `quarantined`.
- Gold expectations: drafted with a parser-independent count; user spot-checks.

## Progress
- Phase 0 done: 8 fixtures + MANIFEST + EXPECTED.md (spot-check boxes still open for the user).
- Phase 1 done (2026-12-06): `statute_parser.py`; 51 parser tests; all 8 fixtures lossless and equal to the gold counts; 15/15 parser mutations caught.
- Contract changes for Phase 2: Act block types become caption / heading / section / attestation / annex (migration 0003 widens the `document_sections.block_type` CHECK: adds `heading`, `attestation`); tables are kept inside their section, not as `table` blocks.
- Phase 2 done (2026-12-06): migration 0003 (validation_results; heading/attestation block types), checks, quarantine path, Acts collectable. Exit gate met offline: `batch "RA 10863"` collects; all 8 fixture Acts pass every blocking check; parser bugs (dropped section, changed digit, dropped footnote), wrong page, unknown layout, empty Act and corrupted storage quarantine. 381 tests; 20/20 check/wiring mutations caught.
