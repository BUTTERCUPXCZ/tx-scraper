# Operations and performance
## Initial defaults (not measured)
One active batch, one concurrent request per host, minimum one-second interval, 30-second network timeout, three retries, 20 MiB HTML limit configurable within safe bounds, 50-record pages. Keep idle CPU under 1% and combined idle RAM under 300 MB as aspirational targets; measure before asserting. No browser automation unless source requires it and access permits.
## Observability
Structured local logs with job_id, registry_id, stage, duration, attempt, error_code. Record fetch/parse/validate/store durations, bytes, job counts and failure reason. Rotate logs by size, cap disk usage and retain enough diagnostics. Do not log launch token. Display backend health and data directory.
## Recovery
On startup run migrations after backup, mark stale running jobs interrupted, reconcile raw artifact files, allow retry. If DB locked, bounded retry and visible error. If disk full, stop writes, mark job failed when persistence possible, retain previous versions. On source layout change quarantine extraction and update fixture/parser tests. Backups include consistent DB snapshot, referenced raw artifacts and manifest. Restore into separate location and verify hashes before switching.
## Update checks
Manual re-scrape in MVP. Conditional GET using ETag/Last-Modified if supported; 304 unchanged. Never assume missing page implies repeal. Later scheduling requires explicit user opt-in and policy review.
