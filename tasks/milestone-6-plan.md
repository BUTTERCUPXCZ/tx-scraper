# Milestone 6 — Review and exports

Exit gate (docs/13): approved-only export verified, links.json included.
Specs: docs/06 (document_reviews, export_history), docs/07 (review, exports routes), docs/08 (review workflow),
docs/09 (Validation, Exports pages), docs/10 (formats, manifest), docs/12 (export tests), docs/14.

## Rules carried from the specs
- Approval belongs to one exact version; a new version needs its own review (never copied).
- Approve only when no quarantine-severity check failed. Reject is always allowed.
- Review status (pending/approved/rejected) is separate from quality (pass/fail) and legal status. Approval is
  fidelity of the extraction, not legal certification; the export says so.
- Legal status is recorded per version by a reviewer with written evidence (append-only `legal_status_records`);
  with no record it is `unknown`. The version row stays immutable.
- Reviewer name typed in the dialog and remembered locally (UI); stored as `reviewer_label`.
- Export only approved versions whose quarantine checks pass; the version IDs are fixed when the export starts.
- Write to a temporary directory, then rename; history is marked completed only after success. No paths from the API.
- Exact stored text, UTF-8, deterministic order (document_type, identifier, ordinal). No generated text.

## Phase 1 — Review (backend + UI)
1. Migration 0004: `document_reviews` (append-only: version_id, decision, reviewer_label, reason, reviewed_at) and
   `legal_status_records` (append-only: version_id, status, evidence, evidence_url, reviewer_label, recorded_at). (S)
2. Review service + `POST /versions/{id}/review` (approve/reject, reason, reviewer label): 409 if a quarantine
   check failed; reason required to reject, and to approve when a review-severity check warned or was not checked.
   Latest review wins; history kept. `review_status` added to VersionView/DocumentView; documents filter by it. (M)
2b. `POST /versions/{id}/legal-status` (status from the closed list, evidence text required, optional https evidence
   URL, reviewer label); latest record wins; history listed. (S)
3. Link verification: `POST /registry/links/{id}/verify` (reviewer label) for the seeded amendment links. (S)
4. UI: Validation page (versions awaiting review, checks with evidence, approve/reject dialog with reason),
   legal-status dialog with evidence, review badge in Datasets, Approved tile on Dashboard, Verify button on
   amendment links. (M)
Checkpoint: API + vitest tests, mutation checks, your review.

## Phase 2 — Exports
5. Migration 0005 `export_history` (status, format, version_ids, relative_path, manifest_json, error, created and
   completed times). Export writer: JSONL, JSON, Markdown + manifest.json (schema 1.1, export ID, timestamp, version IDs, counts,
   files with SHA-256, quality/review status, legal-status warning) + links.json (links between exported Acts,
   with `verified`). Temporary dir then atomic rename into `<data_dir>/exports/<export_id>/`. (M)
6. `POST /exports` (explicit version_ids + format → 202), `GET /exports/{id}`, `GET /exports`; runs off the event
   loop; refuses unapproved/quarantined versions (409, listing them). Startup recovery marks unfinished exports
   failed and removes their temporary dirs. (M)
7. UI: Exports page (pick approved versions, format, start, progress, history, manifest) and "Save to folder…"
   via a restricted Tauri command (export ID only; copies the finished export to the folder the user picks). (M)
Exit gate: offline demo approves fixture Acts, exports all 3 formats; tests check approved-only selection,
ordering, exact text equals stored sections, manifest counts and hashes match files, links.json present,
quarantined/unreviewed refused, crash mid-export leaves no half export.

## Not in this milestone
SSE, backups/restore (M7), packaging (M8).

## Risks
| Risk | Mitigation |
|---|---|
| Record schema in docs/10 lacks fields the spec text asks for (title_path, parser version, review metadata) | add them as extra keys, keep schema_version 1.1 keys unchanged; document in docs/10 |
| Approving a version that a later collection supersedes | approval stays on that version; the new one shows pending |
| Large exports blocking the API | writer runs in a worker thread; one export at a time |

## Progress
- Phase 1 done (2026-12-06): migration 0004 (document_reviews, legal_status_records), review/legal-status/link-verify routes, review status in catalog views and filters, Approved on the dashboard; Validation page (pending list, checks with evidence, approve/reject/legal-status dialogs, history), review badges in Datasets, Verify on amendment links. Backend 436 tests, frontend 28; mutations 16/16 after one added assertion and one redundant correlate removed. Bug found by tests: the review-status filter's nested subquery was uncorrelated and matched every document.
- Phase 2 done (2026-12-06): migration 0005 (export_history), export service/files/routes, startup recovery, Tauri `save_export` with the dialog plugin, Exports page. Backend 456 tests, frontend 33, Rust 6; export mutations 24/24 after adding unit tests for exact text/ordering/UTF-8 and moving the temp-folder assertion out of the swallowed error path. Exit gate met offline on the demo data with the real server: 6 Acts approved, quarantined RA 3720 refused (409), JSONL/JSON/Markdown each 6 documents / 1315 records, every manifest hash matches, links.json has RA 12066 amends RA 8424 (unverified). Gap: decision ponente not stored by collection (null in exports).
