# TX Dataset Scraper
Local-first desktop tool for collecting Philippine customs laws and related Supreme Court decisions from Lawphil. Reuse the existing Lawphil code from CaseLens by copying it (see docs/04); do not rebuild it. This package contains specifications, not an implemented application.

## Start here
1. Read [AGENTS.md](AGENTS.md) and [CLAUDE.md](CLAUDE.md).
2. Review [scope](docs/01-product-requirements.md), [architecture](docs/02-architecture.md) and [repository layout](docs/03-repository-layout.md).
3. Inspect the existing scraper and follow the [integration contract](docs/04-scraper-integration.md).
4. Implement the [roadmap](docs/13-roadmap.md), using the [acceptance criteria](docs/14-acceptance-criteria.md).

## Stack
Tauri 2 / Rust, React 19 / TypeScript / Vite, shadcn/ui, TanStack Query and Router, pnpm; Python / FastAPI / uv, SQLAlchemy 2 / Alembic / SQLite, Pydantic, Pytest. Use existing scraper dependencies where possible.

## Documentation index
- [Product requirements](docs/01-product-requirements.md)
- [Architecture](docs/02-architecture.md)
- [Repository layout](docs/03-repository-layout.md)
- [Existing scraper integration](docs/04-scraper-integration.md)
- [Source registry](docs/05-source-registry.md)
- [Database](docs/06-database.md)
- [API](docs/07-api.md)
- [Data quality](docs/08-data-quality.md)
- [Desktop UI](docs/09-desktop-ui.md)
- [Exports](docs/10-exports.md)
- [Security](docs/11-security.md)
- [Testing](docs/12-testing.md)
- [Roadmap](docs/13-roadmap.md)
- [Acceptance criteria](docs/14-acceptance-criteria.md)
- [Setup and packaging](docs/15-setup-packaging.md)
- [Operations and performance](docs/16-operations.md)
- [Architecture decisions](docs/17-decisions.md)

## Boundaries
No RAG, embeddings, LLM, MCP, agents, cloud, Kafka, Redis or microservices. Collection is not legal certification. The initial registry is a candidate corpus and must be verified against source pages and amendments.
