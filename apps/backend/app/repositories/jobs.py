from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import DocumentVersion, LawRegistry, ScrapingJob, ScrapingJobItem

ACTIVE_JOB_STATUSES = ("queued", "running")
UNFINISHED_ITEM_STATUSES = ("queued", "running")


class JobRepository:
    """Jobs and their items. Runs inside the caller's transaction; never commits."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def registry_entries(self, registry_ids: Sequence[int]) -> dict[int, LawRegistry]:
        rows = self._session.scalars(select(LawRegistry).where(LawRegistry.id.in_(registry_ids)))
        return {row.id: row for row in rows}

    def create(self, registry_ids: Sequence[int]) -> int:
        job = ScrapingJob(status="queued", total=len(registry_ids))
        self._session.add(job)
        self._session.flush()
        self._session.add_all(ScrapingJobItem(job_id=job.id, registry_id=rid, status="queued") for rid in registry_ids)
        self._session.flush()
        return job.id

    def get(self, job_id: int) -> ScrapingJob | None:
        return self._session.get(ScrapingJob, job_id)

    def get_item(self, item_id: int) -> ScrapingJobItem | None:
        return self._session.get(ScrapingJobItem, item_id)

    def queued_item_ids(self, job_id: int) -> list[int]:
        return list(
            self._session.scalars(
                select(ScrapingJobItem.id)
                .where(ScrapingJobItem.job_id == job_id, ScrapingJobItem.status == "queued")
                .order_by(ScrapingJobItem.id)
            )
        )

    def status_counts(self, job_id: int) -> dict[str, int]:
        rows = self._session.execute(
            select(ScrapingJobItem.status, func.count())
            .where(ScrapingJobItem.job_id == job_id)
            .group_by(ScrapingJobItem.status)
        )
        return {status: count for status, count in rows}

    def items_with_identifiers(
        self, job_id: int, limit: int | None = None, offset: int = 0
    ) -> list[tuple[ScrapingJobItem, str, str | None]]:
        """Each item with its entry's identifier and the source of the version it produced (None without one)."""
        rows = self._session.execute(
            select(ScrapingJobItem, LawRegistry.identifier, DocumentVersion.source_key)
            .join(LawRegistry, LawRegistry.id == ScrapingJobItem.registry_id)
            .outerjoin(DocumentVersion, DocumentVersion.id == ScrapingJobItem.version_id)
            .where(ScrapingJobItem.job_id == job_id)
            .order_by(ScrapingJobItem.id)
            .limit(limit)
            .offset(offset)
        )
        return [(item, identifier, source_key) for item, identifier, source_key in rows]

    def registry_ids_with_status(self, job_id: int, statuses: Sequence[str]) -> list[int]:
        return list(
            self._session.scalars(
                select(ScrapingJobItem.registry_id)
                .where(ScrapingJobItem.job_id == job_id, ScrapingJobItem.status.in_(statuses))
                .order_by(ScrapingJobItem.id)
            )
        )

    def count_jobs(self) -> int:
        return self._session.scalar(select(func.count()).select_from(ScrapingJob))

    def count_items(self, job_id: int) -> int:
        return self._session.scalar(select(func.count()).select_from(ScrapingJobItem).where(ScrapingJobItem.job_id == job_id))

    def list_jobs(self, limit: int, offset: int) -> list[ScrapingJob]:
        return list(
            self._session.scalars(select(ScrapingJob).order_by(ScrapingJob.id.desc()).limit(limit).offset(offset))
        )

    def mark_unfinished_items(self, job_id: int, status: str, finished_at: datetime) -> int:
        return self._session.execute(
            update(ScrapingJobItem)
            .where(ScrapingJobItem.job_id == job_id, ScrapingJobItem.status.in_(UNFINISHED_ITEM_STATUSES))
            .values(status=status, finished_at=finished_at)
        ).rowcount

    def oldest_queued_job_id(self) -> int | None:
        return self._session.scalar(
            select(ScrapingJob.id).where(ScrapingJob.status == "queued").order_by(ScrapingJob.id).limit(1)
        )

    def active_job_ids(self) -> list[int]:
        return list(self._session.scalars(select(ScrapingJob.id).where(ScrapingJob.status.in_(ACTIVE_JOB_STATUSES))))
