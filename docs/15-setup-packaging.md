# Development setup and packaging
## Prerequisites
Python 3.12 proposed baseline, uv, Node LTS, pnpm, Rust stable and platform Tauri 2 prerequisites. Verify compatibility against existing scraper dependencies before pinning versions. Linux first (current development environment), Windows packaging separately if required. See https://v2.tauri.app/start/prerequisites/ for platform requirements.
## Bootstrap (after scaffold exists)
```sh
cd apps/backend
uv sync
export TXDS_DATA_DIR=/absolute/path/outside/the/repo   # required; no default
uv run python -m app.cli migrate
uv run python -m app.cli seed                          # 37 Acts + amendment links from configs/
uv run python -m app.cli collect "G.R. No. 180046"     # one registry entry (decisions only for now)
uv run python -m app.cli batch "G.R. No. 180046" "G.R. No. 173931"   # one job, items in this order
uv run python -m app.cli jobs [job_id]                 # list jobs, or one job's items
uv run python -m app.cli cancel <job_id>               # from a second terminal; stops before the next item
uv run python -m app.cli retry <job_id>                # new job for failed/cancelled/interrupted items
uv run python -m app.cli recover                       # mark crashed jobs interrupted, remove unreferenced raw files
# collect, batch and retry use the E-Library fallback by themselves (docs/04); there is no separate command.
uv run pytest -q
TXDS_API_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))') \
  uv run uvicorn app.main:app --host 127.0.0.1 --port 8765   # startup migrates, takes the runner lock, recovers
```
Desktop app (M5): from the repository root, `pnpm install`, then `pnpm --dir apps/desktop tauri dev`. The Tauri shell starts the backend itself: a fresh 64-hex-character token and a free loopback port per launch, `uv run --frozen uvicorn` in `apps/backend` (override with `TXDS_BACKEND_DIR`), data in the OS app-data directory (Linux: `~/.local/share/local.txdatasetscraper.desktop`). The UI waits on `/api/v1/health` behind a startup screen and shows the reason if the backend exits. Closing the app sends SIGTERM (the backend cancels its running job, 10 s grace) and kills after 15 s; on Linux the backend also gets SIGTERM if the shell dies. Do not also run the manual server on the same data directory: the second one fails with `runner_busy`. Checks: `pnpm --dir apps/desktop test`, `pnpm --dir apps/desktop build`, `cargo test` in `apps/desktop/src-tauri`. Theme: shadcn preset `b7Br7G7Ci` (style base-maia, Base UI, mist, Inter) applied with `pnpm dlx shadcn@latest apply --preset b7Br7G7Ci`; add components with `pnpm dlx shadcn@latest add <name>` in `apps/desktop`. Packaged builds (PyInstaller sidecar) are M7; the M5 shell runs from the repository only.
## Production packaging
Package FastAPI entrypoint with PyInstaller (initial candidate; validate dependencies). Build separately per OS/architecture, include Alembic migrations and necessary assets. Register Tauri sidecar binary with correct target-triple suffix and minimal capabilities. Tauri obtains data directory, launches child, receives port and readiness, securely passes launch token, handles termination. Run `pnpm --dir apps/desktop tauri build` once scripts configured. Test clean install without system Python. Preserve app-local data across upgrades; backup before schema changes. Never ship personal database or scraped content in installer.
