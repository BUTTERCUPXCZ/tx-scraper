# MVP acceptance criteria
- [ ] CaseLens Lawphil code copied with origin comments (not imported); characterization tests pass.
- [ ] All 37 Act entries and the supplied G.R. list configurable, filterable by category; individual URLs verified before collection approval.
- [ ] Amendment links seeded unverified and reviewable.
- [ ] Decisions stored as ordered caption, body, ruling, footnote and opinion blocks.
- [ ] Single and batch collection persist job/item results.
- [ ] Original HTML bytes, SHA-256, source URL and timestamp preserved.
- [ ] Ordered legal sections and complete text stored in SQLite; era and large-Act gold fixtures pass.
- [ ] Duplicate collection idempotent; revisions immutable.
- [ ] Identity mismatch/incomplete extraction quarantined with evidence.
- [ ] Technical review and legal status independent; unknown status visible.
- [ ] Cancel and retry work; interrupted jobs recover on restart.
- [ ] Dashboard, registry, document preview and validation accessible.
- [ ] JSON/JSONL/Markdown exports include manifest and approved versions only.
- [ ] API loopback-only, authenticated, SSRF and HTML safety checks tested.
- [ ] Backup and restore verified with raw artifacts.
- [ ] Tauri sidecar starts/stops correctly on packaged target OS.
- [ ] No RAG, agents, MCP, embeddings or cloud dependencies introduced.

Completion requires actual test evidence. Collection coverage is measured against registry, not entire legal corpus. Performance targets are provisional until benchmarked.
