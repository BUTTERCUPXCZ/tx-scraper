# Engineering instructions for coding agents
Read README and relevant specifications before making changes. Inspect existing code and tests first; never assume the scraper signature or replace working functionality. Document integration differences before changing contracts.

- Python backend: N-Layer, OOP where state or abstraction warrants it, SOLID, explicit dependencies, typed interfaces and Pydantic boundary DTOs. Controllers orchestrate HTTP only; services own workflow; repositories own persistence; infrastructure implements adapters. Do not expose ORM entities as API responses.
- Preserve existing Lawphil scraper behind an adapter. Use fixture-based characterization tests before refactoring. Avoid new scraping frameworks unless needed.
- Prefer cohesive modules; do not pad files to satisfy arbitrary line counts. Keep methods focused and dependencies explicit.
- Use uv for Python and pnpm for JS. Commit lockfiles. Pin tested versions; do not invent compatibility claims.
- SQLite is sole database; no cloud services. Use migrations, foreign keys, bounded writes and explicit transactions.
- Never rewrite source legal text with AI. Preserve original bytes, hashes and provenance. Unknown legal status stays unknown. Automated quality checks are not legal approval.
- Do not bypass rate limits, access restrictions or authentication. Never execute scraped HTML. Validate all URLs and redirects.
- No unrelated refactors, speculative features or hidden network dependencies. Do not add RAG, MCP or LLM integrations.
- For each task: state intended files, implement smallest complete vertical slice, add tests, run relevant checks, report actual results and unresolved issues. Never claim tests ran unless executed.
- No secrets or local database files in Git. No destructive migrations without backup and explicit approval.
- Update docs when implementation contracts change. Ask before changing scope, deleting existing data or replacing the scraper.
