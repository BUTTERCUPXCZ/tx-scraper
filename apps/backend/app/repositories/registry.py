from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dto.registry_seed import SeedEntry, SeedSource
from app.models import LawRegistry, RegistryLink, Source


class RegistryRepository:
    """Registry persistence. Runs inside the caller's transaction; never commits."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def source_id(self, key: str) -> int | None:
        return self._session.scalar(select(Source.id).where(Source.key == key))

    def add_source(self, source: SeedSource) -> int:
        row = Source(key=source.key, name=source.name, base_url=source.base_url, allowed_hosts_json=source.allowed_hosts)
        self._session.add(row)
        self._session.flush()
        return row.id

    def entry_id(self, jurisdiction: str, document_type: str, identifier: str) -> int | None:
        return self._session.scalar(
            select(LawRegistry.id).where(
                LawRegistry.jurisdiction == jurisdiction,
                LawRegistry.document_type == document_type,
                LawRegistry.identifier == identifier,
            )
        )

    def entry_ids_by_identifier(self, identifier: str) -> list[int]:
        return list(self._session.scalars(select(LawRegistry.id).where(LawRegistry.identifier == identifier)))

    def fill_short_name(self, entry_id: int, short_name: str | None) -> None:
        """Names entries loaded before short names existed; never overwrites one already set."""
        row = self._session.get(LawRegistry, entry_id)
        if short_name and row.short_name is None:
            row.short_name = short_name

    def add_entry(self, entry: SeedEntry, source_id: int) -> int:
        row = LawRegistry(
            source_id=source_id,
            jurisdiction=entry.jurisdiction,
            document_type=entry.document_type,
            identifier=entry.identifier,
            short_name=entry.short_name,
            year=entry.year,
            category=entry.category,
            expected_title=entry.expected_title,
            target_url=entry.target_url,
            fallback_url=entry.fallback_url,
            priority=entry.priority,
            enabled=entry.enabled,
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def link_exists(self, source_id: int, target_id: int, relationship: str) -> bool:
        return (
            self._session.scalar(
                select(RegistryLink.id).where(
                    RegistryLink.source_registry_id == source_id,
                    RegistryLink.target_registry_id == target_id,
                    RegistryLink.relationship == relationship,
                )
            )
            is not None
        )

    def add_link(self, source_id: int, target_id: int, relationship: str, origin: str) -> None:
        self._session.add(
            RegistryLink(
                source_registry_id=source_id, target_registry_id=target_id, relationship=relationship, origin=origin
            )
        )
        self._session.flush()
