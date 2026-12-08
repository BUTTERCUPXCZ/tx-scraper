"""Batch jobs (docs/02 execution model, docs/07 lifecycle).

Everything is persisted before work starts, each item commits on its own, and cancellation is a database flag
checked before each item, so it also works from another process. Network fetching stays outside transactions.
"""
import logging
from collections.abc import Callable, Sequence
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.dto.jobs import JobItemView, JobProgress
from app.exceptions.collection import CollectionError
from app.exceptions.jobs import JobError
from app.interfaces.collector import DocumentCollector
from app.models import ScrapingJob
from app.repositories.jobs import ACTIVE_JOB_STATUSES, JobRepository

log = logging.getLogger(__name__)

SUCCESS_STATUSES = ("collected", "unchanged")
TERMINAL_ITEM_STATUSES = ("collected", "unchanged", "quarantined", "failed", "cancelled", "interrupted")
RETRYABLE_ITEM_STATUSES = ("failed", "cancelled", "interrupted")


class ScrapingJobService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        collector: DocumentCollector,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._session_factory = session_factory
        self._collector = collector
        self._clock = clock

    # -- creating -----------------------------------------------------------------------------

    def create_job(self, registry_ids: Sequence[int]) -> int:
        """Persist a job and all its items as queued. Rejects bad selections and a second active job."""
        if not registry_ids:
            raise JobError("empty_selection", "select at least one registry entry")
        if len(set(registry_ids)) != len(registry_ids):
            raise JobError("duplicate_selection", "the selection lists a registry entry twice")
        with self._session_factory.begin() as session:  # BEGIN IMMEDIATE: check and insert under one lock
            repo = JobRepository(session)
            active = repo.active_job_ids()
            if active:
                raise JobError("job_active", f"job {active[0]} is still queued or running")
            entries = repo.registry_entries(registry_ids)
            missing = [rid for rid in registry_ids if rid not in entries]
            if missing:
                raise JobError("unknown_registry_entry", f"no registry entries {missing}")
            disabled = [entries[rid].identifier for rid in registry_ids if not entries[rid].enabled]
            if disabled:
                raise JobError("registry_entry_disabled", f"disabled: {', '.join(disabled)}")
            return repo.create(registry_ids)

    def retry_job(self, job_id: int) -> int:
        """New job for this job's failed, cancelled and interrupted items (docs/07). Never automatic."""
        with self._session_factory() as session:
            repo = JobRepository(session)
            if repo.get(job_id) is None:
                raise JobError("job_not_found", f"no job {job_id}")
            registry_ids = repo.registry_ids_with_status(job_id, RETRYABLE_ITEM_STATUSES)
        if not registry_ids:
            raise JobError("nothing_to_retry", f"job {job_id} has no failed, cancelled or interrupted items")
        return self.create_job(registry_ids)

    # -- running ------------------------------------------------------------------------------

    async def run_job(self, job_id: int) -> JobProgress:
        with self._session_factory.begin() as session:
            job = self._require_job(JobRepository(session), job_id)
            if job.status != "queued":
                raise JobError("job_not_runnable", f"job {job_id} is {job.status}, not queued")
            job.status = "running"
            job.started_at = self._clock()

        fatal = False
        while not fatal:
            item = self._start_next_item(job_id)
            if item is None:  # no queued items left, or cancel requested
                break
            item_id, registry_id = item
            fatal = await self._run_item(item_id, registry_id)

        self._finish(job_id, fatal)
        return self.progress(job_id)

    def _start_next_item(self, job_id: int) -> tuple[int, int] | None:
        with self._session_factory.begin() as session:
            repo = JobRepository(session)
            if repo.get(job_id).cancel_requested:
                return None
            queued = repo.queued_item_ids(job_id)
            if not queued:
                return None
            item = repo.get_item(queued[0])
            item.status = "running"
            item.attempt_count += 1
            item.started_at = self._clock()
            return item.id, item.registry_id

    async def _run_item(self, item_id: int, registry_id: int) -> bool:
        """Collect one item and commit its outcome. Returns True on an unexpected fault: the job must stop."""
        outcome: dict = {}
        fatal = False
        try:
            result = await self._collector.collect(registry_id)
            outcome = {"status": result.status, "version_id": result.version_id}
            if result.status == "quarantined":
                outcome |= {"error_code": "failed_checks", "error_message": ", ".join(result.failed_checks)}
        except CollectionError as exc:
            outcome = {"status": "failed", "error_code": exc.code, "error_message": str(exc)}
        except Exception:
            # Unknown fault (disk full, bug): record it and stop writing more (docs/16). Details go to the log only.
            log.exception("job item %s (registry %s) failed unexpectedly", item_id, registry_id)
            outcome = {"status": "failed", "error_code": "internal_error", "error_message": "unexpected error; see logs"}
            fatal = True
        with self._session_factory.begin() as session:
            item = JobRepository(session).get_item(item_id)
            for field, value in outcome.items():
                setattr(item, field, value)
            item.finished_at = self._clock()
        return fatal

    def abort_job(self, job_id: int) -> None:
        """A fault outside item processing: the job ends `failed`, its unfinished items `cancelled`."""
        self._finish(job_id, fatal=True)

    def _finish(self, job_id: int, fatal: bool) -> None:
        now = self._clock()
        with self._session_factory.begin() as session:
            repo = JobRepository(session)
            job = repo.get(job_id)
            stopped_early = fatal or job.cancel_requested
            if stopped_early:
                repo.mark_unfinished_items(job_id, "cancelled", now)
            counts = repo.status_counts(job_id)
            # A cancel that arrived after the last item finished stopped nothing: report the real outcome.
            cancelled = job.cancel_requested and counts.get("cancelled", 0) > 0
            job.status = _final_status(counts, job.total, cancelled=cancelled, fatal=fatal)
            job.finished_at = now

    # -- reading and cancelling ---------------------------------------------------------------

    def oldest_queued_job_id(self) -> int | None:
        with self._session_factory() as session:
            return JobRepository(session).oldest_queued_job_id()

    def active_job_ids(self) -> list[int]:
        with self._session_factory() as session:
            return JobRepository(session).active_job_ids()

    def request_cancel(self, job_id: int) -> None:
        with self._session_factory.begin() as session:
            job = self._require_job(JobRepository(session), job_id)
            if job.status not in ACTIVE_JOB_STATUSES:
                raise JobError("job_not_active", f"job {job_id} is {job.status}")
            job.cancel_requested = True

    def progress(self, job_id: int) -> JobProgress:
        with self._session_factory() as session:
            repo = JobRepository(session)
            return _progress(self._require_job(repo, job_id), repo.status_counts(job_id))

    def list_jobs(self, limit: int = 50, offset: int = 0) -> list[JobProgress]:
        with self._session_factory() as session:
            repo = JobRepository(session)
            return [_progress(job, repo.status_counts(job.id)) for job in repo.list_jobs(limit, offset)]

    def count_jobs(self) -> int:
        with self._session_factory() as session:
            return JobRepository(session).count_jobs()

    def count_items(self, job_id: int) -> int:
        with self._session_factory() as session:
            repo = JobRepository(session)
            self._require_job(repo, job_id)
            return repo.count_items(job_id)

    def items(self, job_id: int, limit: int | None = None, offset: int = 0) -> list[JobItemView]:
        with self._session_factory() as session:
            repo = JobRepository(session)
            self._require_job(repo, job_id)
            return [
                JobItemView(
                    item_id=item.id, registry_id=item.registry_id, identifier=identifier, status=item.status,
                    attempt_count=item.attempt_count, version_id=item.version_id, source_key=source_key,
                    error_code=item.error_code, error_message=item.error_message,
                )
                for item, identifier, source_key in repo.items_with_identifiers(job_id, limit, offset)
            ]

    @staticmethod
    def _require_job(repo: JobRepository, job_id: int) -> ScrapingJob:
        job = repo.get(job_id)
        if job is None:
            raise JobError("job_not_found", f"no job {job_id}")
        return job


def _final_status(counts: dict[str, int], total: int, cancelled: bool, fatal: bool) -> str:
    if fatal:
        return "failed"
    if cancelled:
        return "cancelled"
    succeeded = sum(counts.get(s, 0) for s in SUCCESS_STATUSES)
    if succeeded == total:
        return "completed"
    return "failed" if succeeded == 0 else "partial_failed"


def _progress(job: ScrapingJob, counts: dict[str, int]) -> JobProgress:
    return JobProgress(
        job_id=job.id,
        status=job.status,
        total=job.total,
        done=sum(counts.get(s, 0) for s in TERMINAL_ITEM_STATUSES),
        succeeded=sum(counts.get(s, 0) for s in SUCCESS_STATUSES),
        by_status=counts,
        cancel_requested=job.cancel_requested,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )
