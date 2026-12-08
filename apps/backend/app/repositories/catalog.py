"""Read queries for the registry, documents and versions. Runs inside the caller's session; never writes."""
from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.repositories.check_runs import newest_run
from app.models import (
    Document,
    DocumentReview,
    DocumentSection,
    DocumentVersion,
    LawRegistry,
    RawArtifact,
    RegistryLink,
    ScrapingJobItem,
    Source,
    ValidationResult,
)


class CatalogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    # -- registry ---------------------------------------------------------------------------

    def sources(self) -> list[Source]:
        return list(self._session.scalars(select(Source).order_by(Source.id)))

    def source_keys(self, source_ids: set[int]) -> dict[int, str]:
        return dict(self._session.execute(select(Source.id, Source.key).where(Source.id.in_(source_ids))).all())

    def registry_page(self, filters: dict, limit: int, offset: int) -> tuple[list[LawRegistry], int]:
        query = select(LawRegistry)
        for column in ("document_type", "category", "priority", "enabled"):
            if filters.get(column) is not None:
                query = query.where(getattr(LawRegistry, column) == filters[column])
        if filters.get("q"):
            query = query.where(LawRegistry.identifier.ilike(f"%{filters['q']}%"))  # bound parameter, not SQL text
        return self._page(query.order_by(LawRegistry.id), limit, offset)

    def registry_entry(self, registry_id: int) -> LawRegistry | None:
        return self._session.get(LawRegistry, registry_id)

    def all_registry_entries(self) -> list[LawRegistry]:
        return list(self._session.scalars(select(LawRegistry).order_by(LawRegistry.id)))

    def links(self) -> list[tuple[RegistryLink, str, str]]:
        source, target = LawRegistry.__table__.alias("s"), LawRegistry.__table__.alias("t")
        rows = self._session.execute(
            select(RegistryLink, source.c.identifier, target.c.identifier)
            .join(source, source.c.id == RegistryLink.source_registry_id)
            .join(target, target.c.id == RegistryLink.target_registry_id)
            .order_by(RegistryLink.id)
        )
        return [(link, s, t) for link, s, t in rows]

    # -- collection state -------------------------------------------------------------------

    def documents_by_registry(self, registry_ids: Sequence[int]) -> dict[int, Document]:
        rows = self._session.scalars(select(Document).where(Document.registry_id.in_(registry_ids)))
        return {d.registry_id: d for d in rows}

    def latest_version_ids(self, document_ids: Sequence[int]) -> dict[int, int]:
        rows = self._session.execute(
            select(DocumentVersion.document_id, func.max(DocumentVersion.id))
            .where(DocumentVersion.document_id.in_(document_ids))
            .group_by(DocumentVersion.document_id)
        )
        return dict(rows.all())

    def version_source_keys(self, version_ids: Sequence[int]) -> dict[int, str]:
        rows = self._session.execute(
            select(DocumentVersion.id, DocumentVersion.source_key).where(DocumentVersion.id.in_(version_ids))
        )
        return dict(rows.all())

    def version_counts(self, document_ids: Sequence[int]) -> dict[int, int]:
        rows = self._session.execute(
            select(DocumentVersion.document_id, func.count())
            .where(DocumentVersion.document_id.in_(document_ids))
            .group_by(DocumentVersion.document_id)
        )
        return dict(rows.all())

    def failed_checks(self, version_ids: Sequence[int]) -> dict[int, list[str]]:
        rows = self._session.execute(
            select(ValidationResult.version_id, ValidationResult.check_key)
            .where(
                ValidationResult.version_id.in_(version_ids),
                ValidationResult.outcome == "fail",
                ValidationResult.severity == "quarantine",
                newest_run(),
            )
            .order_by(ValidationResult.id)
        )
        failed: dict[int, list[str]] = {}
        for version_id, key in rows:
            failed.setdefault(version_id, []).append(key)
        return failed

    def last_item_status(self, registry_ids: Sequence[int]) -> dict[int, str]:
        last = (
            select(ScrapingJobItem.registry_id, func.max(ScrapingJobItem.id).label("item_id"))
            .where(ScrapingJobItem.registry_id.in_(registry_ids))
            .group_by(ScrapingJobItem.registry_id)
            .subquery()
        )
        rows = self._session.execute(
            select(last.c.registry_id, ScrapingJobItem.status).join(ScrapingJobItem, ScrapingJobItem.id == last.c.item_id)
        )
        return dict(rows.all())

    # -- documents and versions -------------------------------------------------------------

    def documents_page(self, filters: dict, limit: int, offset: int) -> tuple[list[tuple[Document, LawRegistry]], int]:
        query = select(Document, LawRegistry).join(LawRegistry, LawRegistry.id == Document.registry_id)
        for column in ("document_type", "category"):
            if filters.get(column):
                query = query.where(getattr(LawRegistry, column) == filters[column])
        if filters.get("q"):
            pattern = f"%{filters['q']}%"
            query = query.where(LawRegistry.identifier.ilike(pattern) | Document.title.ilike(pattern))
        if filters.get("review_status"):
            decision = _focus_decision()
            query = query.where(decision.is_(None) if filters["review_status"] == "pending" else decision == filters["review_status"])
        total = self._session.scalar(select(func.count()).select_from(query.subquery()))
        rows = self._session.execute(query.order_by(Document.id).limit(limit).offset(offset))
        return [(d, r) for d, r in rows], total

    def document(self, document_id: int) -> tuple[Document, LawRegistry] | None:
        row = self._session.execute(
            select(Document, LawRegistry).join(LawRegistry, LawRegistry.id == Document.registry_id).where(Document.id == document_id)
        ).first()
        return (row[0], row[1]) if row else None

    def versions(self, document_id: int) -> list[tuple[DocumentVersion, RawArtifact]]:
        rows = self._session.execute(
            select(DocumentVersion, RawArtifact)
            .join(RawArtifact, RawArtifact.id == DocumentVersion.raw_artifact_id)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.id.desc())
        )
        return [(v, r) for v, r in rows]

    def version(self, version_id: int) -> tuple[DocumentVersion, RawArtifact] | None:
        row = self._session.execute(
            select(DocumentVersion, RawArtifact)
            .join(RawArtifact, RawArtifact.id == DocumentVersion.raw_artifact_id)
            .where(DocumentVersion.id == version_id)
        ).first()
        return (row[0], row[1]) if row else None

    def section_counts(self, version_ids: Sequence[int]) -> dict[int, int]:
        rows = self._session.execute(
            select(DocumentSection.version_id, func.count())
            .where(DocumentSection.version_id.in_(version_ids))
            .group_by(DocumentSection.version_id)
        )
        return dict(rows.all())

    def sections_page(self, version_id: int, limit: int, offset: int) -> tuple[list[DocumentSection], int]:
        query = select(DocumentSection).where(DocumentSection.version_id == version_id).order_by(DocumentSection.ordinal)
        return self._page(query, limit, offset)

    def validations(self, version_id: int) -> list[ValidationResult]:
        return list(
            self._session.scalars(
                select(ValidationResult).where(ValidationResult.version_id == version_id, newest_run()).order_by(ValidationResult.id)
            )
        )

    def _page(self, query: Select, limit: int, offset: int) -> tuple[list, int]:
        total = self._session.scalar(select(func.count()).select_from(query.subquery()))
        return list(self._session.scalars(query.limit(limit).offset(offset))), total


def _focus_decision():
    """Latest review decision of the version a document is judged by: its current one, else its newest."""
    # Explicit correlate: `newest` sits two levels down, where auto-correlation would pull `documents` into its own
    # FROM and match every document.
    newest = (
        select(func.max(DocumentVersion.id)).where(DocumentVersion.document_id == Document.id)
        .correlate(Document).scalar_subquery()
    )
    focus = func.coalesce(Document.current_version_id, newest)
    return (
        select(DocumentReview.decision).where(DocumentReview.version_id == focus)
        .order_by(DocumentReview.id.desc()).limit(1).scalar_subquery()
    )
