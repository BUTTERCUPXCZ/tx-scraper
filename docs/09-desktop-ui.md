# Desktop UI specification
React 19 / TypeScript / Vite, shadcn/ui, TanStack Query and Router, pnpm. Tauri owns process lifecycle and filesystem dialogs. All DB access via FastAPI; no duplicate persistence logic in Rust or frontend.
| Page | Required UI |
|---|---|
| Dashboard | registry coverage, collected/approved/failed counts, recent jobs |
| Sources | registry table, filters (document type, category, priority), add/edit target, enabled toggle, amendment links with verify action |
| Scraping | selection, start batch, progress, per-item status, cancel/retry |
| Datasets | paginated search, version selector, ordered sections, safe raw text preview |
| Validation | check results with evidence, approve/reject reason, legal status distinct |
| Exports | selected approved versions, format, progress, open destination |
| Settings | local storage path, read-only runtime diagnostics, conservative rate settings |

## State behavior
Show loading, empty, disconnected and error states. Disable conflicting actions while active. Confirm cancellation and destructive actions. Reconnect to backend and refetch persisted state after reload. Never display raw scraped HTML using innerHTML. Use text rendering and safe links opened via controlled native action. Use keyboard navigation, focus indicators, accessible labels and non-color status cues. Paginate large text and tables; do not load full corpus into frontend memory.
## Desktop lifecycle
Show startup screen until authenticated readiness check passes; startup error includes retry and log location. Close during active job asks user whether to cancel and exit or stay. Tauri sends graceful shutdown, waits bounded time then terminates child; recovery marks interrupted jobs. No background collection after desktop exit in MVP.

## Usability (after M6)
- "Where this came from" panel (Datasets, Validation): source URL, download time, page fingerprint, and each automatic check as a plain sentence with its verdict in words (Passed / Failed / Check by eye / Not checked), plus an overall line. Raw evidence stays under "Check details".
- "Open on Lawphil": Tauri command `open_source(url)` opens the page in the system browser; the shell accepts only `https://lawphil.net` or `www.lawphil.net` without port or user info; the webview has no opener permission.
- Sidebar shows the data folder; on Linux anything other than `~/.local/share/<identifier>` (e.g. the XDG_DATA_HOME demo) is flagged "Other data folder (demo or test)".
- Dashboard "Getting started" (shown until something is approved): load list → download → review → export, with a "Load the 37 Acts" button (POST /registry/seed).
- Plain labels: quarantined = "Needs attention", partial_failed = "Some failed", pending = "Not reviewed"; badges carry a one-line meaning; Sources has a state legend; Scraping says which site, the pace and an estimated duration before starting.
