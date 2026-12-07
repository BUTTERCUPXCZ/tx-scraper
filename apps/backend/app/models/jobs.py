from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, UtcDateTime
from app.models.vocabulary import ITEM_STATUSES, JOB_STATUSES, one_of


class ScrapingJob(CreatedAt, Base):
    """One batch. Counts are derived from its items, never stored twice (docs/07)."""

    __tablename__ = "scraping_jobs"
    __table_args__ = (
        CheckConstraint(one_of("status", JOB_STATUSES), name="status"),
        CheckConstraint("total >= 1", name="total_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    total: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)


class ScrapingJobItem(Base):
    """One registry entry within a job; items run in id order."""

    __tablename__ = "scraping_job_items"
    __table_args__ = (
        UniqueConstraint("job_id", "registry_id"),
        CheckConstraint(one_of("status", ITEM_STATUSES), name="status"),
        CheckConstraint("attempt_count >= 0", name="attempt_count_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("scraping_jobs.id", ondelete="RESTRICT"))
    registry_id: Mapped[int] = mapped_column(ForeignKey("law_registry.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    version_id: Mapped[int | None] = mapped_column(ForeignKey("document_versions.id", ondelete="RESTRICT"))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
