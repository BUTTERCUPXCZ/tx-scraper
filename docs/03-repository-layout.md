# Repository layout
```text
tx-dataset-scraper/
  AGENTS.md
  CLAUDE.md
  README.md
  docs/
  configs/law_registry.json        # 37 Acts + G.R. list (docs/05)
  configs/amendment_links.json     # curated, unverified links (docs/05)
  apps/
    backend/
      app/
        controllers/
        services/{scraping,documents,validation,review,export}/
        repositories/
        models/
        interfaces/
        dto/
        validations/
        exceptions/
        infrastructure/{scrapers,parsers,storage,database}/   # scrapers/lawphil/ = code copied from CaseLens
        dependencies/
        config/
        main.py
      migrations/
      tests/{unit,integration,characterization,fixtures}/
      pyproject.toml
      uv.lock
    desktop/
      src/{components,features,hooks,services,routes,types,lib}/
      src-tauri/
      package.json
  scripts/
  .github/workflows/
  pnpm-workspace.yaml
  pnpm-lock.yaml
```
Runtime files live outside the repository under Tauri's platform app-local-data directory: `database/tx_datasets.db`, `raw/`, `exports/`, `logs/`, `backups/`. Pass the absolute data directory to FastAPI at startup. Add runtime data, secrets, caches, build outputs and virtual environments to .gitignore. Do not store mutable DB inside the application bundle.
