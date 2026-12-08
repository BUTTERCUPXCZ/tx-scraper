"""Create and edit registry entries from the UI (docs/05, docs/07). Validation is the seed's: HTTPS lawphil.net, the
allowed path prefixes, and a URL that names the same Act or G.R. number and year as the identifier; a fallback address
must pass the E-Library policy and is for Acts only (docs/SPEC-elibrary-fallback.md)."""
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.dto.catalog import RegistryEntryCreate, RegistryEntryUpdate
from app.dto.registry_seed import SeedEntry
from app.exceptions.api import ApiError
from app.models import LawRegistry
from app.repositories.registry import RegistryRepository

SOURCE_KEY = "lawphil"  # the only approved source in the MVP (docs/05)


class RegistryEntryService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def create(self, request: RegistryEntryCreate) -> int:
        entry = _validated({"source_key": SOURCE_KEY, "jurisdiction": "PH", **request.model_dump()})
        with self._session_factory.begin() as session:
            repo = RegistryRepository(session)
            source_id = repo.source_id(SOURCE_KEY)
            if source_id is None:
                raise ApiError(400, "source_not_seeded", "run the registry seed first; the Lawphil source is missing")
            if repo.entry_id(*entry.identity) is not None:
                raise ApiError(409, "registry_entry_exists", f"{entry.identifier} is already in the registry")
            return repo.add_entry(entry, source_id)

    def update(self, registry_id: int, request: RegistryEntryUpdate) -> None:
        changes = request.model_dump(exclude_unset=True)
        with self._session_factory.begin() as session:
            row = session.get(LawRegistry, registry_id)
            if row is None:
                raise ApiError(404, "registry_entry_not_found", f"no registry entry {registry_id}")
            merged = _validated({
                "source_key": SOURCE_KEY, "jurisdiction": row.jurisdiction, "document_type": row.document_type,
                "identifier": row.identifier, "year": row.year, "category": row.category, "priority": row.priority,
                "target_url": row.target_url, "fallback_url": row.fallback_url, "enabled": row.enabled, **changes,
            })
            row.enabled, row.target_url, row.priority = merged.enabled, merged.target_url, merged.priority
            row.fallback_url = merged.fallback_url


def _validated(fields: dict) -> SeedEntry:
    try:
        return SeedEntry.model_validate(fields)
    except ValidationError as exc:
        problems = [{"field": ".".join(str(p) for p in e["loc"]) or "entry", "message": e["msg"]} for e in exc.errors()]
        raise ApiError(400, "invalid_registry_entry", problems[0]["message"], {"problems": problems}) from exc
