# Implementation roadmap
Illustrative 14-day schedule, dependent on desktop packaging and on how much statute layouts vary. Implement vertical slices, not all layers in isolation. Decisions come first because the copied CaseLens decision parser already works, so the full flow is proven before the new statute parser is written.
| Days | Milestone | Exit gate |
|---|---|---|
| 1–2 | Copy CaseLens Lawphil code (docs/04), scaffold backend | characterization tests on CaseLens decision fixtures pass; health API |
| 3–4 | SQLite migrations, registry seed (37 Acts, G.R. list, amendment links), raw-bytes adapter | collect one decision and persist raw bytes + ordered blocks |
| 5–6 | Batch runner, retry, progress | persisted job with cancellation/recovery |
| 7–8 | Statute parser and validation; era and gold fixtures | collect RA 10863; fixture fidelity and quarantine tests for Acts and decisions |
| 9–10 | Tauri dashboard, sources, jobs, datasets | UI operates through local API |
| 11 | Review and exports | approved-only export verified, links.json included |
| 12–13 | Security, backups, failure tests | acceptance gates and restore test |
| 14 | Package and smoke test | clean install and restart on target OS |
## First coding prompt
Read AGENTS.md and docs/04-scraper-integration.md. Copy the CaseLens files listed in docs/04 with origin comments; do not import the CaseLens package. Write characterization tests from CaseLens's decision fixtures before changing copied code. Then implement only the raw-bytes adapter, local database migration, registry seed and a single decision collection flow. Preserve original bytes and extracted text. Report actual tests and integration gaps before starting batch features.
