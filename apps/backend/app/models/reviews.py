"""Human decisions about one exact version (docs/06, docs/08). Append-only: the latest row is the current decision,
earlier rows are history. A new version starts with none: approval and legal status are never copied."""
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UtcDateTime, utc_now
from app.models.vocabulary import LEGAL_STATUSES, REVIEW_DECISIONS, one_of


class DocumentReview(Base):
    """Fidelity review of the extraction. Approval is not legal certification."""

    __tablename__ = "document_reviews"
    __table_args__ = (CheckConstraint(one_of("decision", REVIEW_DECISIONS), name="decision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="RESTRICT"), index=True)
    decision: Mapped[str] = mapped_column(String(16))
    reviewer_label: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    method: Mapped[str] = mapped_column(String(16), default="single", server_default="single")  # single | bulk
    raw_sha256: Mapped[str | None] = mapped_column(String(64))  # the page the reviewer approved; null before 0007


class LegalStatusRecord(Base):
    """A reviewer's statement of legal status with its evidence. No record means `unknown`."""

    __tablename__ = "legal_status_records"
    __table_args__ = (CheckConstraint(one_of("status", LEGAL_STATUSES), name="status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[str] = mapped_column(Text)
    evidence_url: Mapped[str | None] = mapped_column(Text)
    reviewer_label: Mapped[str] = mapped_column(String(200))
    recorded_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
