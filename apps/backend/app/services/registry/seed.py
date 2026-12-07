from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.dto.registry_seed import RegistrySeed
from app.repositories.registry import RegistryRepository


@dataclass(frozen=True)
class SeedReport:
    sources_added: int
    entries_added: int
    entries_kept: int
    links_added: int
    links_kept: int


class RegistrySeedService:
    """Idempotent seed (docs/05). Only missing rows are inserted; existing entries and links are never
    updated, so user changes (URL, enabled, priority, link verification) survive reseeding."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def seed(self, seed: RegistrySeed) -> SeedReport:
        with self._session_factory.begin() as session:  # one transaction: all or nothing
            repo = RegistryRepository(session)

            source_ids: dict[str, int] = {}
            sources_added = 0
            for source in seed.sources:
                existing = repo.source_id(source.key)
                if existing is None:
                    existing = repo.add_source(source)
                    sources_added += 1
                source_ids[source.key] = existing

            entries_added = 0
            act_ids: dict[str, int] = {}
            for entry in seed.entries:
                entry_id = repo.entry_id(*entry.identity)
                if entry_id is None:
                    entry_id = repo.add_entry(entry, source_ids[entry.source_key])
                    entries_added += 1
                else:
                    repo.fill_short_name(entry_id, entry.short_name)
                if entry.document_type == "republic_act":
                    act_ids[entry.identifier] = entry_id

            links_added = 0
            for link in seed.links:
                source_id, target_id = act_ids[link.source], act_ids[link.target]
                if not repo.link_exists(source_id, target_id, link.relationship):
                    repo.add_link(source_id, target_id, link.relationship, origin="seed")
                    links_added += 1

        return SeedReport(
            sources_added=sources_added,
            entries_added=entries_added,
            entries_kept=len(seed.entries) - entries_added,
            links_added=links_added,
            links_kept=len(seed.links) - links_added,
        )
