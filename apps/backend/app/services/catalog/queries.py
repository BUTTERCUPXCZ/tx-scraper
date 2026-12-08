"""Read side of the API: registry with collection state, documents, versions, sections, checks, raw preview and the
dashboard summary. Plain reads; every state shown is derived from stored rows (docs/08 completeness)."""
from collections.abc import Sequence

from sqlalchemy.orm import Session, sessionmaker

from app.dto.catalog import (
    COLLECTION_STATES,
    DashboardSummary,
    DocumentView,
    RawPreview,
    RegistryEntryView,
    RegistryLinkView,
    SectionView,
    SourceView,
    ValidationView,
    VersionView,
)
from app.exceptions.api import ApiError
from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.interfaces.raw_store import RawStore
from app.models import LawRegistry
from app.repositories.catalog import CatalogRepository
from app.repositories.jobs import JobRepository
from app.repositories.reviews import ReviewRepository
from app.services.review.reviews import legal_view, review_view

MAX_PREVIEW_CHARACTERS = 200_000


class CatalogService:
    def __init__(self, session_factory: sessionmaker[Session], raw_store: RawStore) -> None:
        self._session_factory = session_factory
        self._raw_store = raw_store

    # -- registry ---------------------------------------------------------------------------

    def sources(self) -> list[SourceView]:
        with self._session_factory() as session:
            return [
                SourceView(key=s.key, name=s.name, base_url=s.base_url, allowed_hosts=s.allowed_hosts_json, enabled=s.enabled)
                for s in CatalogRepository(session).sources()
            ]

    def registry(self, filters: dict, limit: int, offset: int) -> tuple[list[RegistryEntryView], int]:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            entries, total = repo.registry_page(filters, limit, offset)
            return _registry_views(repo, entries), total

    def registry_entry(self, registry_id: int) -> RegistryEntryView:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            entry = repo.registry_entry(registry_id)
            if entry is None:
                raise ApiError(404, "registry_entry_not_found", f"no registry entry {registry_id}")
            return _registry_views(repo, [entry])[0]

    def links(self) -> list[RegistryLinkView]:
        with self._session_factory() as session:
            return [
                RegistryLinkView(
                    id=link.id, source_identifier=s, target_identifier=t, relationship=link.relationship,
                    origin=link.origin, verified=link.verified, reviewer_label=link.reviewer_label,
                    reviewed_at=link.reviewed_at,
                )
                for link, s, t in CatalogRepository(session).links()
            ]

    def summary(self) -> DashboardSummary:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            entries = repo.all_registry_entries()
            enabled = [e for e in entries if e.enabled]
            views = _registry_views(repo, enabled)
            by_state = {state: 0 for state in COLLECTION_STATES}
            by_type: dict[str, int] = {}
            for view in views:
                by_state[view.collection_state] += 1
                by_type[view.document_type] = by_type.get(view.document_type, 0) + 1
            active = JobRepository(session).active_job_ids()
            current = [v.current_version_id for v in views if v.current_version_id is not None]
            reviews = ReviewRepository(session).latest_reviews(current)
            approved = sum(1 for vid in current if vid in reviews and reviews[vid].decision == "approved")
            return DashboardSummary(
                registry_total=len(entries), enabled=len(enabled), by_state=by_state, by_document_type=by_type,
                approved=approved,
                active_job_id=active[0] if active else None,
            )

    # -- documents and versions -------------------------------------------------------------

    def documents(self, filters: dict, limit: int, offset: int) -> tuple[list[DocumentView], int]:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            rows, total = repo.documents_page(filters, limit, offset)
            return _document_views(repo, rows), total

    def document(self, document_id: int) -> DocumentView:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            row = repo.document(document_id)
            if row is None:
                raise ApiError(404, "document_not_found", f"no document {document_id}")
            return _document_views(repo, [row])[0]

    def versions(self, document_id: int) -> list[VersionView]:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            row = repo.document(document_id)
            if row is None:
                raise ApiError(404, "document_not_found", f"no document {document_id}")
            return _version_views(repo, row[0].current_version_id, repo.versions(document_id))

    def version(self, version_id: int) -> VersionView:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            version, raw = self._require_version(repo, version_id)
            document, _ = repo.document(version.document_id)
            return _version_views(repo, document.current_version_id, [(version, raw)])[0]

    def sections(self, version_id: int, limit: int, offset: int) -> tuple[list[SectionView], int]:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            self._require_version(repo, version_id)
            rows, total = repo.sections_page(version_id, limit, offset)
            return [
                SectionView(ordinal=s.ordinal, block_type=s.block_type, section_label=s.section_label,
                            title_path=s.title_path, content=s.content)
                for s in rows
            ], total

    def validations(self, version_id: int) -> list[ValidationView]:
        with self._session_factory() as session:
            repo = CatalogRepository(session)
            self._require_version(repo, version_id)
            return [
                ValidationView(check_key=r.check_key, outcome=r.outcome, severity=r.severity, evidence=r.evidence_json,
                               validator_version=r.validator_version, checked_at=r.checked_at)
                for r in repo.validations(version_id)
            ]

    def raw_preview(self, version_id: int, start: int, length: int) -> RawPreview:
        with self._session_factory() as session:
            _, raw = self._require_version(CatalogRepository(session), version_id)
            sha256, relative_path, content_type, byte_size = raw.sha256, raw.relative_path, raw.content_type, raw.byte_size
        text = decode_html(self._raw_store.read(relative_path), content_type)
        return RawPreview(
            sha256=sha256, content_type=content_type, byte_size=byte_size, total_characters=len(text),
            start=start, text=text[start:start + length],
        )

    @staticmethod
    def _require_version(repo: CatalogRepository, version_id: int):
        row = repo.version(version_id)
        if row is None:
            raise ApiError(404, "version_not_found", f"no version {version_id}")
        return row


def _registry_views(repo: CatalogRepository, entries: Sequence[LawRegistry]) -> list[RegistryEntryView]:
    ids = [e.id for e in entries]
    documents = repo.documents_by_registry(ids)
    latest = repo.latest_version_ids([d.id for d in documents.values()])
    failed = repo.failed_checks(list(latest.values()))
    last_items = repo.last_item_status(ids)
    keys = repo.source_keys({e.source_id for e in entries})
    views = []
    for entry in entries:
        document = documents.get(entry.id)
        state = _state(document, latest, failed, last_items.get(entry.id))
        views.append(RegistryEntryView(
            id=entry.id, source_key=keys[entry.source_id], document_type=entry.document_type, identifier=entry.identifier,
            short_name=entry.short_name,
            year=entry.year, category=entry.category, priority=entry.priority, target_url=entry.target_url,
            fallback_url=entry.fallback_url, enabled=entry.enabled, collection_state=state, document_id=document.id if document else None,
            current_version_id=document.current_version_id if document else None,
        ))
    return views


def _document_views(repo: CatalogRepository, rows) -> list[DocumentView]:
    document_ids = [d.id for d, _ in rows]
    latest = repo.latest_version_ids(document_ids)
    failed = repo.failed_checks(list(latest.values()))
    counts = repo.version_counts(document_ids)
    focus = {d.id: d.current_version_id or latest.get(d.id) for d, _ in rows}
    reviews = ReviewRepository(repo.session).latest_reviews([v for v in focus.values() if v is not None])
    sources = repo.version_source_keys([v for v in focus.values() if v is not None])
    return [
        DocumentView(
            id=d.id, registry_id=r.id, identifier=r.identifier, short_name=r.short_name, document_type=r.document_type,
            category=r.category, priority=r.priority,
            title=d.title, current_version_id=d.current_version_id, source_key=sources.get(focus[d.id]),
            version_count=counts.get(d.id, 0),
            collection_state=_state(d, latest, failed, None),
            review_status=reviews[focus[d.id]].decision if focus[d.id] in reviews else "pending",
        )
        for d, r in rows
    ]


def _version_views(repo: CatalogRepository, current_id: int | None, rows) -> list[VersionView]:
    version_ids = [v.id for v, _ in rows]
    failed = repo.failed_checks(version_ids)
    sections = repo.section_counts(version_ids)
    review_repo = ReviewRepository(repo.session)
    reviews, legal = review_repo.latest_reviews(version_ids), review_repo.latest_legal_status(version_ids)
    return [
        VersionView(
            id=v.id, document_id=v.document_id, is_current=v.id == current_id, parser_version=v.parser_version,
            source_key=v.source_key, source_url=v.source_url, fetched_at=v.fetched_at, issued_date=v.issued_date,
            legal_status=legal[v.id].status if v.id in legal else "unknown",
            legal_status_record=legal_view(legal[v.id]) if v.id in legal else None,
            review_status=reviews[v.id].decision if v.id in reviews else "pending",
            review=review_view(reviews[v.id]) if v.id in reviews else None,
            content_hash=v.content_hash, raw_sha256=raw.sha256, section_count=sections.get(v.id, 0),
            failed_checks=failed.get(v.id, []),
        )
        for v, raw in rows
    ]


def _state(document, latest: dict[int, int], failed: dict[int, list[str]], last_item: str | None) -> str:
    if document is not None and document.id in latest:
        if latest[document.id] in failed:
            return "quarantined"
        if document.current_version_id is not None:
            return "collected"
    return "failed" if last_item == "failed" else "not_collected"
