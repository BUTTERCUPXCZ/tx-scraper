"""Export history rows and the read snapshot an export is written from. Runs in the caller's session; never commits."""
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Document, DocumentReview, DocumentSection, DocumentVersion, ExportRecord, LawRegistry, LegalStatusRecord, RawArtifact,
    RegistryLink, ValidationResult,
)
from app.repositories.reviews import ReviewRepository


@dataclass(frozen=True)
class VersionSnapshot:
    version: DocumentVersion
    document: Document
    entry: LawRegistry
    raw: RawArtifact
    sections: list[DocumentSection]
    checks: list[ValidationResult]
    review: DocumentReview | None
    legal: LegalStatusRecord | None


class ExportRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, record: ExportRecord) -> None:
        self._session.add(record)
        self._session.flush()

    def get(self, export_id: str) -> ExportRecord | None:
        return self._session.scalar(select(ExportRecord).where(ExportRecord.export_id == export_id))

    def running(self) -> list[ExportRecord]:
        return list(self._session.scalars(select(ExportRecord).where(ExportRecord.status == "running")))

    def page(self, limit: int, offset: int) -> tuple[list[ExportRecord], int]:
        total = self._session.scalar(select(func.count()).select_from(ExportRecord))
        rows = self._session.scalars(select(ExportRecord).order_by(ExportRecord.id.desc()).limit(limit).offset(offset))
        return list(rows), total

    def snapshots(self, version_ids: Sequence[int]) -> list[VersionSnapshot]:
        rows = self._session.execute(
            select(DocumentVersion, Document, LawRegistry, RawArtifact)
            .join(Document, Document.id == DocumentVersion.document_id)
            .join(LawRegistry, LawRegistry.id == Document.registry_id)
            .join(RawArtifact, RawArtifact.id == DocumentVersion.raw_artifact_id)
            .where(DocumentVersion.id.in_(version_ids))
        ).all()
        reviews = ReviewRepository(self._session)
        latest_review, latest_legal = reviews.latest_reviews(version_ids), reviews.latest_legal_status(version_ids)
        return [
            VersionSnapshot(
                version=v, document=d, entry=e, raw=r,
                sections=list(self._session.scalars(
                    select(DocumentSection).where(DocumentSection.version_id == v.id).order_by(DocumentSection.ordinal)
                )),
                checks=reviews.checks(v.id), review=latest_review.get(v.id), legal=latest_legal.get(v.id),
            )
            for v, d, e, r in rows
        ]

    def links_between(self, registry_ids: Sequence[int]) -> list[tuple[RegistryLink, str, str]]:
        source, target = LawRegistry.__table__.alias("s"), LawRegistry.__table__.alias("t")
        rows = self._session.execute(
            select(RegistryLink, source.c.identifier, target.c.identifier)
            .join(source, source.c.id == RegistryLink.source_registry_id)
            .join(target, target.c.id == RegistryLink.target_registry_id)
            .where(RegistryLink.source_registry_id.in_(registry_ids), RegistryLink.target_registry_id.in_(registry_ids))
            .order_by(source.c.identifier, target.c.identifier, RegistryLink.relationship)
        )
        return [(link, s, t) for link, s, t in rows]
