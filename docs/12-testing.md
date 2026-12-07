# Testing strategy
## Suites
| Suite | Coverage |
|---|---|
| Characterization | Copied CaseLens code (decoder, HTTP client, decision parser) using CaseLens's saved decision HTML and `EXPECTED.md`, run before any change to copied files |
| Unit | URL policy, parser, normalization, hashes, identity, review, export DTO |
| Integration | Real temporary SQLite, migrations, repository constraints, API auth, runner |
| Failure | timeout, 429 Retry-After, redirects, wrong Act, empty/truncated HTML, disk full |
| Concurrency | cancellation, serialized writes, duplicate submission, restart recovery |
| Export | UTF-8, counts, ordering, exact text, hashes, approved-only selection |
| Desktop | sidecar readiness, crash, close, reload and packaged smoke tests |

## Fixtures
Save HTML snapshots with source/date/hash. Include nested sections, lettered subsections, tables, annexes, malformed HTML and changed navigation. Gold fixtures manually verified against source.
- **Decisions:** reuse CaseLens fixtures (`gr_148263_2009`, `gr_173931_2009`, `gr_180046_2009`, `gr_183905_2009`, `gr_211972_2015`) and their `EXPECTED.md`.
- **Layout eras (Acts):** one fixture per era: RA 3720 (1963), RA 6969 (1990), RA 8424 (1997), RA 9165 (2002), RA 10863 (2016), RA 12066 (2024).
- **Large Acts:** RA 10863, 8424, 8293, 7394 and 9165 get gold expectations in `EXPECTED.md`: hand-checked section count plus first and last section labels.
- **Amending Act:** at least one (e.g. RA 10963) proving quoted amended sections stay inside the amending section.
- Fixtures are downloaded once, at the normal request pace, after checking robots.txt. Do not use live requests in ordinary CI. Optional live smoke test explicitly enabled and rate-limited.
## Minimum scenarios
1. Collect same law twice: one version, second unchanged.
2. Change legal text: new version, prior approval retained only on prior version.
3. Wrong Act, wrong G.R. number, unknown layout or missing section: quarantined, export blocked.
4. Cancel batch: no new items start; completed items retained.
5. Crash during write: recovery reconciles orphan artifact and interrupted items.
6. Export approved version: manifest counts and hashes match.
7. Invalid token and forbidden host: blocked.
8. Reopen app: stored data and jobs visible.
## CI
Backend `uv run pytest`; frontend `pnpm test` and `pnpm build` after scripts configured; Rust `cargo test` as applicable. Run migration smoke tests on empty and existing fixture databases. Package smoke test on target OS. No claims of passed tests until commands run.
