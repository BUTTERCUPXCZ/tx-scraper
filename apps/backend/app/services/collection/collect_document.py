import hashlib
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.dto.collection import CollectionResult
from app.exceptions.collection import CollectionError
from app.exceptions.scraping import ScrapeError, SourceNotFoundError
from app.infrastructure.scrapers.elibrary.statute_parser import ElibraryStatuteParser
from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.infrastructure.scrapers.lawphil.html_parser import LawphilCaseParser
from app.infrastructure.scrapers.lawphil.ports import CaseParser
from app.infrastructure.scrapers.lawphil.statute_parser import LawphilStatuteParser
from app.interfaces.raw_store import RawStore
from app.interfaces.scraper import Scraper, ScrapeResult
from app.models import LawRegistry
from app.repositories.documents import DocumentRepository
from app.services.collection.extraction import DECISION_PARSER_VERSION, Extraction, extract_decision, extract_statute
from app.services.validation import checks

__all__ = ["CollectDocumentService", "DECISION_PARSER_VERSION"]


class CollectDocumentService:
    """Collect one registry entry (docs/04 processing sequence): fetch, store raw bytes, parse, run the docs/08
    checks, persist. A fetch that fails raises CollectionError and persists nothing. A page that fails a blocking
    check is still stored with its blocks and evidence, but quarantined: it never becomes the current version.
    The network fetch happens outside any database transaction.

    An Act whose Lawphil page answers not found, and that has a recorded `fallback_url`, is fetched from the
    E-Library instead (docs/SPEC-elibrary-fallback.md); every other Lawphil failure is reported as it is."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        scraper: Scraper,
        raw_store: RawStore,
        parser: CaseParser | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        statute_parser: LawphilStatuteParser | None = None,
        fallback_scraper: Scraper | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._scraper = scraper
        self._raw_store = raw_store
        self._parser = parser or LawphilCaseParser()
        self._statute_parser = statute_parser or LawphilStatuteParser()
        self._fallback_scraper = fallback_scraper
        self._elibrary_parser = ElibraryStatuteParser()
        self._clock = clock

    async def collect(self, registry_id: int) -> CollectionResult:
        entry = self._load_entry(registry_id)

        fetched, source_key = await self._fetch(entry)
        fetched_at = self._clock()

        if "html" not in fetched.content_type.lower():
            raise CollectionError("unexpected_content_type", f"expected HTML, got {fetched.content_type!r}")
        html = decode_html(fetched.raw_bytes, fetched.content_type)
        if entry.document_type == "republic_act":
            parser = self._elibrary_parser if source_key == "elibrary" else self._statute_parser
            extracted = extract_statute(html, fetched.final_url, entry.identifier, parser, source_key)
        else:
            extracted = extract_decision(html, fetched.final_url, entry.identifier, self._parser)

        text_hash = _normalized_text_hash(extracted)
        if source_key == "elibrary" and extracted.blocks:
            if (same := self._same_elibrary_text(registry_id, extracted.parser_version, text_hash)) is not None:
                return same

        # Artifact first, metadata second (docs/02): a crash in between leaves only an orphan file.
        stored = self._raw_store.save(fetched.raw_bytes)
        reread = hashlib.sha256(self._raw_store.read(stored.relative_path)).hexdigest()
        results = [*extracted.checks, checks.integrity(stored.sha256, reread)]
        failed = tuple(r.check_key for r in results if r.quarantines)

        with self._session_factory.begin() as session:
            repo = DocumentRepository(session)
            raw_id = repo.raw_artifact_id(stored, fetched.content_type)
            document = repo.document_for(registry_id, extracted.title)
            existing = repo.version_id(document.id, raw_id, extracted.parser_version)
            if existing is not None:
                if repo.checked_by(existing) != checks.VALIDATOR_VERSION:
                    # Same page, same parser, newer checks: record a new run; the earlier one stays as history.
                    repo.add_check_results(existing, results, checks.VALIDATOR_VERSION, self._clock())
                    was_current = document.current_version_id == existing
                    if not failed and not was_current and repo.make_current_if_newest(document, existing):
                        return CollectionResult(
                            "collected", registry_id, document.id, existing, stored.sha256, source_key=source_key
                        )
                earlier = repo.failed_check_keys(existing)
                status = "quarantined" if earlier else "unchanged"
                return CollectionResult(status, registry_id, document.id, existing, stored.sha256, earlier, source_key)
            version_id = repo.add_version(
                document,
                raw_id,
                extracted.parser_version,
                extracted.blocks,
                source_url=fetched.final_url,
                fetched_at=fetched_at,
                issued_date=extracted.issued_date,
                content_hash=text_hash,
                make_current=not failed,
                source_key=source_key,
            )
            repo.add_check_results(version_id, results, checks.VALIDATOR_VERSION, self._clock())
            status = "quarantined" if failed else "collected"
            return CollectionResult(status, registry_id, document.id, version_id, stored.sha256, failed, source_key)

    async def _fetch(self, entry: LawRegistry) -> tuple[ScrapeResult, str]:
        try:
            return await self._scraper.scrape(entry.target_url), "lawphil"
        except SourceNotFoundError as exc:
            usable = entry.document_type == "republic_act" and entry.fallback_url and self._fallback_scraper
            if not usable:
                raise CollectionError(exc.code, str(exc)) from exc
        except ScrapeError as exc:
            raise CollectionError(exc.code, str(exc)) from exc
        try:
            return await self._fallback_scraper.scrape(entry.fallback_url), "elibrary"
        except ScrapeError as exc:
            raise CollectionError(exc.code, f"not on Lawphil; {exc}") from exc

    def _same_elibrary_text(self, registry_id: int, parser_version: str, text_hash: str) -> CollectionResult | None:
        """E-Library pages embed a per-visit `csrf_test_name`, so their raw bytes differ on every fetch (Task 7b). The
        same text, read by the same parser and already checked by the current validator, is not a new version: the
        earlier visit's bytes stay the evidence and nothing new is stored."""
        with self._session_factory() as session:
            repo = DocumentRepository(session)
            newest = repo.newest_version(registry_id)
            if newest is None or (newest.source_key, newest.parser_version, newest.content_hash) != (
                "elibrary", parser_version, text_hash
            ):
                return None
            if repo.checked_by(newest.id) != checks.VALIDATOR_VERSION:
                return None
            earlier = repo.failed_check_keys(newest.id)
            return CollectionResult(
                "quarantined" if earlier else "unchanged", registry_id, newest.document_id, newest.id,
                repo.raw_sha256(newest.raw_artifact_id), earlier, "elibrary",
            )

    def _load_entry(self, registry_id: int) -> LawRegistry:
        with self._session_factory() as session:
            entry = session.get(LawRegistry, registry_id)
        if entry is None:
            raise CollectionError("unknown_registry_entry", f"no registry entry {registry_id}")
        if not entry.enabled:
            raise CollectionError("registry_entry_disabled", f"{entry.identifier} is disabled")
        return entry


def _normalized_text_hash(extracted: Extraction) -> str:
    """Hash of the legal text with only whitespace normalized (docs/08), so layout-only page changes are visible as
    a new raw hash but the same text hash."""
    text = " ".join(" ".join(block.content for block in extracted.blocks).split())
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
