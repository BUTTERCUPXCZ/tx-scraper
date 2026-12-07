"""Append-only review and legal-status rows. Runs in the caller's session and transaction; never commits."""
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.repositories.check_runs import newest_run
from app.models import Document, DocumentReview, DocumentVersion, LawRegistry, LegalStatusRecord, RawArtifact, ValidationResult


@dataclass(frozen=True)
class FocusVersion:
    """The version a document is judged by: its current one, else its newest (a quarantined document)."""

    version_id: int
    document_id: int
    identifier: str
    short_name: str | None
    raw_sha256: str


class ReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_review(self, review: DocumentReview) -> None:
        self._session.add(review)
        self._session.flush()

    def add_legal_status(self, record: LegalStatusRecord) -> None:
        self._session.add(record)
        self._session.flush()

    def latest_reviews(self, version_ids: Sequence[int]) -> dict[int, DocumentReview]:
        return self._latest(DocumentReview, version_ids)

    def latest_legal_status(self, version_ids: Sequence[int]) -> dict[int, LegalStatusRecord]:
        return self._latest(LegalStatusRecord, version_ids)

    def reviews(self, version_id: int) -> list[DocumentReview]:
        query = select(DocumentReview).where(DocumentReview.version_id == version_id).order_by(DocumentReview.id.desc())
        return list(self._session.scalars(query))

    def legal_status_records(self, version_id: int) -> list[LegalStatusRecord]:
        query = (
            select(LegalStatusRecord).where(LegalStatusRecord.version_id == version_id).order_by(LegalStatusRecord.id.desc())
        )
        return list(self._session.scalars(query))

    def checks(self, version_id: int) -> list[ValidationResult]:
        return list(self._session.scalars(
            select(ValidationResult).where(ValidationResult.version_id == version_id, newest_run())
        ))

    def checks_by_version(self, version_ids: Sequence[int]) -> dict[int, list[ValidationResult]]:
        rows = self._session.scalars(
            select(ValidationResult).where(ValidationResult.version_id.in_(version_ids), newest_run())
        )
        grouped: dict[int, list[ValidationResult]] = {}
        for row in rows:
            grouped.setdefault(row.version_id, []).append(row)
        return grouped

    def focus_versions(self) -> list[FocusVersion]:
        newest = (
            select(DocumentVersion.document_id, func.max(DocumentVersion.id).label("version_id"))
            .group_by(DocumentVersion.document_id).subquery()
        )
        focus = func.coalesce(Document.current_version_id, newest.c.version_id)
        rows = self._session.execute(
            select(focus, Document.id, LawRegistry.identifier, LawRegistry.short_name, RawArtifact.sha256)
            .join(newest, newest.c.document_id == Document.id)
            .join(LawRegistry, LawRegistry.id == Document.registry_id)
            .join(DocumentVersion, DocumentVersion.id == focus)
            .join(RawArtifact, RawArtifact.id == DocumentVersion.raw_artifact_id)
            .order_by(LawRegistry.identifier)
        )
        return [FocusVersion(*row) for row in rows]

    def raw_sha256(self, version_id: int) -> str:
        return self._session.scalar(
            select(RawArtifact.sha256).join(DocumentVersion, DocumentVersion.raw_artifact_id == RawArtifact.id)
            .where(DocumentVersion.id == version_id)
        )

    def _latest(self, model, version_ids: Sequence[int]) -> dict:
        newest = select(func.max(model.id)).where(model.version_id.in_(version_ids)).group_by(model.version_id)
        return {row.version_id: row for row in self._session.scalars(select(model).where(model.id.in_(newest)))}
