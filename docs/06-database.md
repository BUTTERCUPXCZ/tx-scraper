# SQLite database specification
SQLAlchemy 2 + Alembic. UTC timestamps in ISO 8601; UUID text IDs or integer IDs consistently; store legal dates separately as ISO date or NULL. Foreign keys enabled on every connection. WAL on local disk, busy_timeout=5000, synchronous=NORMAL (FULL if stronger durability required). One writer queue; short transactions, no HTTP inside transaction.

| Table | Fields (besides id and created_at where applicable) | Constraints |
|---|---|---|
| sources | key, name, base_url, allowed_hosts_json, enabled | unique key |
| law_registry | source_id, jurisdiction, document_type, identifier, year, category, target_url, fallback_url, priority, enabled | unique jurisdiction/type/identifier; document_type in (republic_act, decision); category in the 5 values of docs/05 |
| documents | registry_id, title, current_version_id nullable | unique registry_id |
| raw_artifacts | sha256, relative_path, byte_size, content_type | unique sha256 |
| document_versions | document_id, raw_artifact_id, parser_version, full_text, source_url, source_key, fetched_at, legal_status, issued_date, effective_date, content_hash | unique document_id/raw_artifact_id/parser_version |
| document_sections | version_id, ordinal, block_type, title_path, section_label nullable, heading, content, locator_json | unique version_id/ordinal; block_type: caption, heading, section, attestation, annex for Acts (tables stay inside their section as tab-separated rows; `table` unused); caption, body, ruling, footnote, opinion for decisions |
| scraping_jobs | status, total, started_at, finished_at, cancel_requested, created_at | index status; counts derived from items (migration 0002) |
| scraping_job_items | job_id, registry_id, status, attempt_count, version_id nullable, error_code, error_message, started_at, finished_at | unique job_id/registry_id; items run in id order |
| validation_results | version_id, check_key, severity, outcome, evidence_json, validator_version, checked_at | index version_id; outcome in (pass, fail, warn, not_checked); severity in (quarantine, review); append-only (migration 0003) |
| document_reviews | version_id, decision, reviewer_label, reason, reviewed_at | decision in (approved, rejected); no row = pending; latest row is current; append-only (migration 0004) |
| legal_status_records | version_id, status, evidence, evidence_url, reviewer_label, recorded_at | status in the legal-status list; evidence required; latest row is current; no row = unknown; append-only (migration 0004). `document_versions.legal_status` stays `unknown` (versions are immutable); APIs and exports use the latest record |
| document_references | version_id, target_identifier, relationship, evidence_locator, verified | index version_id |
| registry_links | source_registry_id, target_registry_id, relationship, origin, verified, reviewer_label nullable, reviewed_at nullable | unique source/target/relationship; relationship in (amends, repeals); origin `seed` (configs/amendment_links.json); verified false until reviewed; seeded idempotently, user verification preserved |
| export_history | status, format, relative_path, manifest_json, completed_at | index status |
| application_settings | key, value_json | unique key |

## Invariants
Current version belongs to same document; use service check plus transactional update. Versions and raw artifacts immutable. Latest version can be unapproved; exports select explicit approved versions. Approval belongs to exact version; never copy approval to new revision. Technical quality and legal status independent. Unknown dates remain NULL. Foreign key deletion restrict for referenced artifacts/versions; no automatic destructive purge.
Implementation notes: `document_versions.full_text` is exactly the version's blocks joined with newlines; `content_hash` is SHA-256 of that text with whitespace collapsed (docs/08), `raw_artifacts.sha256` of the original bytes. `parser_version` names parser and version, e.g. `lawphil-decision/7`. Decision blocks keep the copied parser's in-text footnote references as `[^N]`. Seeding inserts missing registry rows and links only; it never updates existing ones, so later corrections to `configs/*.json` for an existing entry must be made in the app. Migration 0001 has no downgrade (it would drop collected data); nor do 0002 and 0003. A version is quarantined while it has a validation result with outcome `fail` and severity `quarantine` (derived, not stored); a quarantined version keeps its blocks and evidence but never becomes `current_version_id`.
## Search
Index registry identifier, section version/ordinal, job status and document title. Use parameterized LIKE initially; FTS5 optional after verifying runtime support, with migration and rebuild tests.
## Backup
Use SQLite online backup API, not copying active DB alone under WAL. Include referenced raw artifacts and manifest; test restore to separate directory. Back up before migrations. Never run downgrade that destroys data without approval.

## Migration 0006 (2026-12-06)
`law_registry.short_name` (nullable, ≤120 chars): everyday name such as "Customs Modernization and Tariff Act (CMTA)". Set from `configs/law_registry.json`; reseeding fills it only where it is null, never overwriting.

Migration 0008 (E-Library fallback, additive, no downgrade): `law_registry.fallback_url` (nullable text; the E-Library page
for an Act, docs/05) and `document_versions.source_key` (not null, server default `lawphil`, so every earlier version reads
`lawphil` without rewriting rows; `elibrary` for a fallback version). `source_key` has no CHECK constraint or foreign key:
adding one to `document_versions` would need a table rebuild, and four tables reference it. The one writer
(`DocumentRepository.add_version`) refuses keys outside `vocabulary.SOURCE_KEYS`.
