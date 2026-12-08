# REST and SSE API
Base `/api/v1`; JSON UTF-8; per-launch bearer token except minimal health readiness. All list endpoints paginated (`limit` default 50 max 200, `offset` nonnegative), stable order. Responses typed; errors `{ "code": "...", "message": "...", "details": {}, "request_id": "..." }`. No stack traces in UI.

| Method | Route | Contract |
|---|---|---|
| GET | /health | readiness and app version, no sensitive info |
| GET/POST | /sources | list/register source (approved host policy enforced) |
| GET/POST | /registry | list/create target |
| PATCH | /registry/{id} | update enabled, URL or priority |
| POST | /scraping/jobs | body registry_ids; 202 with job_id |
| GET | /scraping/jobs | list jobs |
| GET | /scraping/jobs/{id} | counts, status and timestamps |
| GET | /scraping/jobs/{id}/items | paginated item results |
| GET | /scraping/jobs/{id}/events | SSE progress |
| POST | /scraping/jobs/{id}/cancel | request cooperative cancellation, 202 |
| POST | /scraping/jobs/{id}/retry | new job for failed/interrupted items, 202 |
| GET | /documents | filter by law, quality, review status |
| GET | /documents/{id} | current version summary |
| GET | /documents/{id}/versions | immutable version history |
| GET | /versions/{id}/sections | ordered legal sections |
| GET | /versions/{id}/raw | safe text preview/download; never executable HTML |
| GET | /versions/{id}/validations | validation report |
| POST | /versions/{id}/validate | rerun deterministic checks |
| POST | /versions/{id}/review | approve/reject, reason, reviewer label |
| POST | /exports | explicit version_ids, format; 202 export_id |
| GET | /exports/{id} | export status and manifest |
| GET | /exports | export history |
| GET | /dashboard/summary | registry coverage and quality counts |

**Implemented (M5 phase 1):** health; GET /sources (no POST: the seed defines the sources, Lawphil and the E-Library fallback); GET /registry (filters document_type, category, priority, enabled, q) with a derived `collection_state` (not_collected / collected / quarantined / failed); GET /registry/{id}; POST /registry (201, validated like the seed: URL policy and identifier/URL match; 409 if it exists); PATCH /registry/{id} (enabled, target_url, priority only); GET /registry/links; all /scraping/jobs routes except events; GET /documents (filters document_type, category, q), /documents/{id}, /documents/{id}/versions, /versions/{id}, /versions/{id}/sections, /versions/{id}/validations, /versions/{id}/raw (decoded page source as JSON text in windows: `start`, `length` ≤ 200 000 characters); GET /dashboard/summary. M6 phase 1: GET /documents also filters `review_status` (pending/approved/rejected, of the current version or the newest when none is current); VersionView carries `review_status`, `review`, `legal_status` and `legal_status_record`; DocumentView `review_status`; summary `approved`. POST /versions/{id}/review `{decision, reviewer_label, reason?}`: 409 `version_quarantined` if a quarantine check failed; 400 `reason_required` to reject, or to approve when a review-severity check failed, warned or was not checked. POST /versions/{id}/legal-status `{status, evidence (≥10 chars), evidence_url? (https, stored only, never fetched), reviewer_label}`. GET /versions/{id}/reviews: history, newest first. POST /registry/links/{id}/verify `{reviewer_label}`. M6 phase 2: exports as in docs/10 (implemented section). Usability: GET /system/info (version, data_dir, seconds_per_page, registry_entries; behind the token, unlike /health) and POST /registry/seed (loads configs/law_registry.json and amendment_links.json; idempotent; no network). Not yet: SSE events (UI polls). Token from `TXDS_API_TOKEN` (≥ 32 characters); `/docs`, `/redoc` and `/openapi.json` are disabled. Errors: JobError codes map to 404 (job_not_found), 409 (job_active, job_not_active, job_not_runnable), else 400.

## Job lifecycle
queued → running → completed / partial_failed / failed / cancelled / interrupted. Item states queued, running, collected, unchanged, quarantined, failed, cancelled, interrupted. Progress = terminal items / total, not success rate. Return separate success count. Reject empty selections and duplicate IDs; reject new batch while active with 409 (MVP).
## SSE
Authenticated fetch-stream client (native EventSource cannot set bearer header). Events `snapshot`, `item_updated`, `job_updated`, `heartbeat`, `terminal`. JSON payload has job_id, status, counts, timestamp. Reconnect by fetching current snapshot; progress is persisted, no guarantee of replay. Heartbeat every 15 seconds; bounded subscriber queues and cleanup on disconnect. UI falls back to polling if SSE unavailable.
## Status codes
400 invalid operation, 401 token invalid, 404 unknown ID, 409 conflict, 422 schema error, 500 unexpected error; external fetch failures recorded on job items rather than blocking HTTP request. Review requires passing required checks; export rejects unapproved versions.

Bulk review: POST /reviews/bulk/preview (BulkScope → {eligible, excluded}) and POST /reviews/bulk (BulkScope + reviewer_label → {approved, excluded}); see docs/08. ReviewView gains method and raw_sha256.

**E-Library fallback (2026-12-08):** RegistryEntryView has `fallback_url` (null when none). PATCH /registry/{id} also takes
`fallback_url`: a value sets it (normalized by the E-Library URL policy), `null` clears it, leaving it out keeps it. A value
outside the policy, or on a decision, answers 400 `invalid_registry_entry` with the reason in `message` (the same convention
as other invalid edits; unknown fields stay 422). POST /registry does not take it. VersionView has `source_key` (`lawphil`
or `elibrary`); DocumentView has `source_key` of the current version (or the newest when none is current); job items have
`source_key` of the version they produced (null without one).
