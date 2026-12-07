# System architecture
```mermaid
flowchart TD
 UI[Tauri React UI] -->|Loopback REST and SSE| C[FastAPI controllers]
 C --> S[Application services]
 S --> A[Scraper interface]
 A --> L[Existing Lawphil adapter]
 L --> W[Lawphil]
 S --> V[Validation and parsing]
 S --> R[Repository interfaces]
 R --> DB[(SQLite)]
 S --> F[Raw and export storage]
```
## Responsibilities and dependencies
| Layer | Responsibility |
|---|---|
| Controllers | Routing, input validation, status codes, DTO mapping |
| Services | Job orchestration, document processing, review, export |
| Interfaces | Scraper, repository, storage and validator contracts |
| Repositories | Queries and persistence, no HTTP or scraping |
| Models | SQLAlchemy persistence entities |
| DTO | Pydantic request/response and internal contracts |
| Infrastructure | Existing scraper adapter, filesystem, SQLite setup |
| Validations/exceptions | Deterministic checks and typed errors |
Composition root wires dependencies using FastAPI dependencies. Services depend on interfaces; infrastructure implements them. No controllers imported into lower layers.
## Execution model
One FastAPI process, one bounded job runner, one concurrent active batch by default. Persist job items before enqueueing. Network requests may run asynchronously; synchronous existing scraper runs in bounded worker thread, never on event loop. Cancellation is cooperative between requests/stages; do not promise instant cancellation of blocking functions. SQLite writes serialized with short transactions. Persist status before sending SSE notifications.
## Failure handling
Interrupted jobs marked interrupted on startup; user retries unfinished items. Each successful item commits independently. Atomic file write via temporary file and rename; clean orphan files on recovery only after verifying no DB references. No distributed transactions: store artifact first, commit metadata second, reconcile on startup. Implemented (M3): whichever process runs jobs or recovery holds an OS file lock on `<data dir>/runner.lock` (flock, released by the OS when the process dies), so recovery never touches a live job; `batch`/`retry` run recovery first. Orphan cleanup only removes `.tmp-*` files and unreferenced hash-named `*.html` files; referenced-but-missing files are reported, never repaired. Every transaction starts with `BEGIN IMMEDIATE` so concurrent writers wait (busy_timeout) instead of failing mid-transaction. An unexpected (non-`CollectionError`) fault fails the item with `internal_error`, stops the job as `failed` and cancels the rest. The API process runs jobs itself (M5): its lifespan migrates, takes the runner lock for the process's lifetime, runs recovery and starts one asyncio runner; a fault around a whole job marks that job `failed` so it is never retried in a loop; on shutdown the active job is asked to cancel and given a bounded grace period, after which recovery handles it.
## SOLID
Separate responsibilities; use scraper Strategy/Adapter for future sources; shared contracts define substitution; segregate read/write interfaces when useful; inject repositories and HTTP adapters. Prefer composition over inheritance beyond explicit contracts.
