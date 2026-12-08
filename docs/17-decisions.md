# Architecture decision record
| Decision | Rationale | Consequence |
|---|---|---|
| Local-first Tauri desktop | lightweight UI and native lifecycle | benchmark actual combined resource usage |
| FastAPI sidecar | reuse Python scraper, typed API | package Python per platform |
| SQLite | single-user offline persistence | serialize writes; no network filesystem |
| N-Layer with SOLID | user-selected maintainability | explicit contracts and dependency injection |
| Copy CaseLens Lawphil code (2026-12-06) | working, tested decoder, client and decision parser; importing CaseLens would pull AI dependencies | origin comments; characterization tests before changes; fixes are not shared back automatically |
| Raw files + SQLite metadata/text | preserve source evidence without bloating DB | backup both, reconcile failures |
| Immutable versions | traceability and change detection | storage growth, controlled retention |
| Manual review | automated checks cannot certify law | approval workflow required |
| Registry-based collection | controlled scope and source load | 37 Acts + supplied G.R. list, not exhaustive |
| Acts and decisions in MVP (2026-12-06) | complete dataset for TX Navigator | two parsers, block_type in sections |
| Lawphil only (2026-12-06; superseded 2026-12-08 for Acts) | one host, one access policy | decisions missing on Lawphil are not found |
| E-Library fallback for Acts (2026-12-08) | the owner needs Acts that Lawphil lacks; Lawphil stays primary | used only on Lawphil `not_found` with a recorded `fallback_url`; own URL policy and throttle; versions record `source_key`; export schema 1.2 (docs/SPEC-elibrary-fallback.md) |
| Decisions before Acts in build order (2026-12-06) | existing parser proves the full flow early | statute parser lands in days 7–8 |
| Fixed category field, 5 values (2026-12-06) | the owner's 5 groups; priority alone cannot filter them | one column, one seed field |
| Manual amendment links (2026-12-06) | automatic detection and consolidation are legal interpretation | registry_links, unverified until reviewed |
| Gold fixtures for large Acts, one fixture per layout era (2026-12-06) | prove completeness without hand-checking every section | unknown layouts quarantined |
| One request at a time, ≥1 s apart (2026-12-06) | polite to Lawphil; ~37 requests per full run | check robots.txt first |
| No AI features | focus on data collection | future TX Navigator consumes exports |

## Open decisions
G.R. list for decisions (owner to supply); live verification of all 37 Act URLs and of the years for the added Acts; robots.txt review; target OS packaging details; exact frontend library versions. No live collection or benchmarks have been performed.
