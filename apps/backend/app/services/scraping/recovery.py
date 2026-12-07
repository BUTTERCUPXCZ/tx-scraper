"""Startup recovery (docs/02 failure handling, docs/16). Call only while holding the runner lock: then no other
process is running a job, so `queued`/`running` rows are stale and unreferenced raw files are crash leftovers."""
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import RawArtifact
from app.repositories.jobs import JobRepository

log = logging.getLogger(__name__)

_ARTIFACT_NAME = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{64}\.html$")
_TEMP_NAME = re.compile(r"^[0-9a-f]{2}/\.tmp-[^/]+\.html$")


@dataclass(frozen=True)
class RecoveryReport:
    jobs_interrupted: int
    items_interrupted: int
    orphan_files_removed: int
    temp_files_removed: int
    missing_files: int  # referenced by the database but absent on disk: reported, never "fixed"

    @property
    def changed_anything(self) -> bool:
        return any((self.jobs_interrupted, self.orphan_files_removed, self.temp_files_removed, self.missing_files))


class RecoveryService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        raw_dir: Path,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._session_factory = session_factory
        self._raw_dir = raw_dir
        self._clock = clock

    def recover(self) -> RecoveryReport:
        jobs, items = self._interrupt_stale_jobs()
        orphans, temps, missing = self._reconcile_raw_files()
        return RecoveryReport(jobs, items, orphans, temps, missing)

    def _interrupt_stale_jobs(self) -> tuple[int, int]:
        now = self._clock()
        with self._session_factory.begin() as session:
            repo = JobRepository(session)
            job_ids = repo.active_job_ids()
            items = 0
            for job_id in job_ids:
                items += repo.mark_unfinished_items(job_id, "interrupted", now)
                job = repo.get(job_id)
                job.status = "interrupted"
                job.finished_at = now
        if job_ids:
            log.warning("marked %d stale job(s) interrupted: %s", len(job_ids), job_ids)
        return len(job_ids), items

    def _reconcile_raw_files(self) -> tuple[int, int, int]:
        with self._session_factory() as session:
            referenced = set(session.scalars(select(RawArtifact.relative_path)))
        on_disk = (
            {p.relative_to(self._raw_dir).as_posix() for p in self._raw_dir.glob("*/*") if p.is_file()}
            if self._raw_dir.is_dir()
            else set()
        )
        orphans = temps = 0
        for relative in sorted(on_disk):
            # Only files this app writes are ever removed; anything else under raw/ is left alone.
            if _TEMP_NAME.match(relative):
                (self._raw_dir / relative).unlink()
                temps += 1
            elif _ARTIFACT_NAME.match(relative) and relative not in referenced:
                (self._raw_dir / relative).unlink()
                orphans += 1
                log.warning("removed unreferenced raw file %s", relative)
        missing = len(referenced - on_disk)
        if missing:
            log.error("%d raw artifact file(s) referenced by the database are missing", missing)
        return orphans, temps, missing
