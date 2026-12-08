"""E-Library fallback in collection (docs/SPEC-elibrary-fallback.md, New behavior 3 and 7): only a Lawphil `not_found`
with a recorded fallback address reaches the E-Library; the version names its source."""
import asyncio
import hashlib
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, update

from app.cli import main
from app.exceptions.collection import CollectionError
from app.infrastructure.scrapers.elibrary.adapter import ElibraryScraper, elibrary_http_client
from app.infrastructure.storage.raw_store import RawArtifactStore
from app.models import Document, DocumentVersion, LawRegistry, ValidationResult
from app.services.collection.collect_document import CollectDocumentService

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "elibrary_statutes" / "ra_10863_2016.html"
FALLBACK = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"
LAWPHIL_PAGE = "ra_10863_2016.html"
ALL_PASS = {
    "layout": "pass", "identity": "pass", "extraction": "pass", "coverage": "pass",
    "fidelity": "pass", "metadata": "pass", "integrity": "pass",
}


SAVED_TOKEN = b"6bd1f55ddb60b0d93f88b590aa50497d"


class FakeElibrary:
    """Serves the saved RA 10863 page at its address; `status` forces an HTTP status for every request. Like the real
    site, each visit gets its own `csrf_test_name` (Checkpoint 2); `edit` changes the page's bytes."""

    def __init__(self) -> None:
        self.requested: list[str] = []
        self.status: int | None = None
        self.edit = lambda page: page

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requested.append(str(request.url))
        if self.status is not None:
            return httpx.Response(self.status)
        if str(request.url) != FALLBACK:
            return httpx.Response(404)
        page = FIXTURE.read_bytes().replace(SAVED_TOKEN, f"{len(self.requested):032x}".encode())
        return httpx.Response(200, content=self.edit(page), headers={"content-type": "text/html; charset=UTF-8"})

    def scraper(self) -> ElibraryScraper:
        http = elibrary_http_client(transport=httpx.MockTransport(self.handler))
        return ElibraryScraper(ElibraryScraper.page_client(http, max_retries=0, sleep=lambda _: None))


@pytest.fixture
def elibrary() -> FakeElibrary:
    return FakeElibrary()


@pytest.fixture
def ra_10863(session_factory, decisions) -> int:
    with session_factory.begin() as session:
        session.execute(update(LawRegistry).where(LawRegistry.identifier == "RA 10863").values(fallback_url=FALLBACK))
    return decisions["RA 10863"]


@pytest.fixture
def service(session_factory, settings, lawphil, elibrary) -> CollectDocumentService:
    return CollectDocumentService(
        session_factory, lawphil.scraper(), RawArtifactStore(settings.raw_dir), fallback_scraper=elibrary.scraper()
    )


def outcomes(session_factory, version_id: int) -> dict[str, str]:
    with session_factory() as session:
        rows = session.scalars(select(ValidationResult).where(ValidationResult.version_id == version_id))
        return {row.check_key: row.outcome for row in rows}


def version_count(session_factory) -> int:
    with session_factory() as session:
        return len(session.scalars(select(DocumentVersion.id)).all())


def test_lawphil_not_found_with_a_fallback_collects_from_the_e_library(session_factory, service, lawphil, elibrary, ra_10863):
    lawphil.fail[LAWPHIL_PAGE] = 404

    result = asyncio.run(service.collect(ra_10863))

    assert (result.status, result.failed_checks, result.source_key) == ("collected", (), "elibrary")
    assert outcomes(session_factory, result.version_id) == ALL_PASS
    served = FIXTURE.read_bytes().replace(SAVED_TOKEN, f"{1:032x}".encode())  # first visit's token
    assert result.raw_sha256 == hashlib.sha256(served).hexdigest()
    with session_factory() as session:
        version = session.get(DocumentVersion, result.version_id)
        assert (version.source_key, version.source_url, version.parser_version) == ("elibrary", FALLBACK, "elibrary-statute/1")
        assert session.get(Document, result.document_id).current_version_id == version.id
    assert elibrary.requested == [FALLBACK]


def test_lawphil_found_never_touches_the_e_library(session_factory, service, elibrary, ra_10863):
    result = asyncio.run(service.collect(ra_10863))

    assert (result.status, result.source_key) == ("collected", "lawphil")
    with session_factory() as session:
        assert session.get(DocumentVersion, result.version_id).source_key == "lawphil"
    assert elibrary.requested == []


def test_lawphil_not_found_without_a_fallback_stays_not_found(session_factory, service, lawphil, elibrary, decisions):
    lawphil.fail[LAWPHIL_PAGE] = 404

    with pytest.raises(CollectionError) as caught:
        asyncio.run(service.collect(decisions["RA 10863"]))

    assert caught.value.code == "not_found"
    assert elibrary.requested == [] and version_count(session_factory) == 0


# retries used up (the fake allows none) end as source_unavailable, as they did before the fallback existed
@pytest.mark.parametrize("status, code", [(429, "source_unavailable"), (500, "source_unavailable"), (503, "source_unavailable")])
def test_other_lawphil_failures_are_reported_and_the_e_library_is_not_tried(
    session_factory, service, lawphil, elibrary, ra_10863, status, code
):
    lawphil.fail[LAWPHIL_PAGE] = status

    with pytest.raises(CollectionError) as caught:
        asyncio.run(service.collect(ra_10863))

    assert caught.value.code == code
    assert elibrary.requested == [] and version_count(session_factory) == 0


def test_a_lawphil_timeout_is_reported_and_the_e_library_is_not_tried(session_factory, settings, elibrary, ra_10863):
    from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
    from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    lawphil = LawphilScraper(ThrottledPageClient(httpx.Client(transport=httpx.MockTransport(timeout)), 1.0, 0, sleep=lambda _: None))
    service = CollectDocumentService(
        session_factory, lawphil, RawArtifactStore(settings.raw_dir), fallback_scraper=elibrary.scraper()
    )
    with pytest.raises(CollectionError) as caught:
        asyncio.run(service.collect(ra_10863))

    assert caught.value.code != "not_found"
    assert elibrary.requested == []


def test_a_failing_fallback_reports_the_e_library_error_and_stores_nothing(session_factory, service, lawphil, elibrary, ra_10863):
    lawphil.fail[LAWPHIL_PAGE] = 404
    elibrary.status = 404

    with pytest.raises(CollectionError, match="E-Library") as caught:
        asyncio.run(service.collect(ra_10863))

    assert caught.value.code == "not_found"
    assert version_count(session_factory) == 0


def test_without_a_fallback_scraper_the_address_is_not_used(session_factory, settings, lawphil, ra_10863):
    lawphil.fail[LAWPHIL_PAGE] = 404
    service = CollectDocumentService(session_factory, lawphil.scraper(), RawArtifactStore(settings.raw_dir))

    with pytest.raises(CollectionError) as caught:
        asyncio.run(service.collect(ra_10863))
    assert caught.value.code == "not_found"


def test_once_lawphil_has_the_act_the_next_collection_is_a_lawphil_version(session_factory, service, lawphil, ra_10863):
    """Lawphil stays primary (spec decision 2): the E-Library version stays as history."""
    lawphil.fail[LAWPHIL_PAGE] = 404
    first = asyncio.run(service.collect(ra_10863))
    del lawphil.fail[LAWPHIL_PAGE]

    second = asyncio.run(service.collect(ra_10863))

    assert (second.status, second.source_key) == ("collected", "lawphil")
    assert second.version_id != first.version_id
    with session_factory() as session:
        assert session.get(Document, second.document_id).current_version_id == second.version_id
        assert session.get(DocumentVersion, first.version_id).source_key == "elibrary"


def raw_files(settings) -> list[Path]:
    return sorted(p for p in settings.raw_dir.rglob("*") if p.is_file())


def test_recollecting_the_same_e_library_text_is_unchanged_and_stores_nothing(
    session_factory, settings, service, lawphil, elibrary, ra_10863
):
    """Task 7b: the per-visit token changes the raw bytes but not the Act."""
    lawphil.fail[LAWPHIL_PAGE] = 404
    first = asyncio.run(service.collect(ra_10863))
    files = raw_files(settings)

    second = asyncio.run(service.collect(ra_10863))

    assert (second.status, second.version_id, second.source_key) == ("unchanged", first.version_id, "elibrary")
    assert second.raw_sha256 == first.raw_sha256  # the bytes kept are the first visit's
    assert version_count(session_factory) == 1 and raw_files(settings) == files
    assert len(elibrary.requested) == 2


def test_one_changed_character_of_e_library_text_is_a_new_version(session_factory, service, lawphil, elibrary, ra_10863):
    lawphil.fail[LAWPHIL_PAGE] = 404
    first = asyncio.run(service.collect(ra_10863))
    elibrary.edit = lambda page: page.replace(b"SEC 1802", b"SEC 1803", 1)

    second = asyncio.run(service.collect(ra_10863))

    assert second.version_id != first.version_id and second.status in ("collected", "quarantined")
    assert version_count(session_factory) == 2


def test_an_unchanged_quarantined_e_library_text_stays_quarantined(session_factory, settings, lawphil, elibrary, ra_10863):
    """A failing parse has no text to compare, so an unreadable page is never matched to an earlier one."""
    lawphil.fail[LAWPHIL_PAGE] = 404
    elibrary.edit = lambda page: page.replace(b"single_content", b"something_else")
    service = CollectDocumentService(
        session_factory, lawphil.scraper(), RawArtifactStore(settings.raw_dir), fallback_scraper=elibrary.scraper()
    )
    first = asyncio.run(service.collect(ra_10863))
    second = asyncio.run(service.collect(ra_10863))
    assert first.status == second.status == "quarantined"
    assert version_count(session_factory) == 2


def test_a_lawphil_layout_only_change_is_still_a_new_version(session_factory, settings, decisions):
    """Lawphil keeps its rule (docs/08): same text hash, new raw hash, new version."""
    from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
    from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient

    saved = (FIXTURE.parents[1] / "lawphil_statutes" / LAWPHIL_PAGE).read_bytes()
    visits: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visits.append(1)
        page = saved if len(visits) == 1 else saved.replace(b"</body>", b"<!-- layout --></body>", 1)
        return httpx.Response(200, content=page, headers={"content-type": "text/html"})

    lawphil = LawphilScraper(ThrottledPageClient(httpx.Client(transport=httpx.MockTransport(handler)), 1.0, 0, sleep=lambda _: None))
    service = CollectDocumentService(session_factory, lawphil, RawArtifactStore(settings.raw_dir))
    first = asyncio.run(service.collect(decisions["RA 10863"]))
    second = asyncio.run(service.collect(decisions["RA 10863"]))

    assert (first.status, second.status) == ("collected", "collected") and second.version_id != first.version_id
    with session_factory() as session:
        hashes = {session.get(DocumentVersion, v).content_hash for v in (first.version_id, second.version_id)}
    assert len(hashes) == 1


def test_a_decision_with_lawphil_not_found_never_tries_the_e_library(service, lawphil, elibrary, decisions):
    name = next(n for n in decisions if n.startswith("G.R."))
    with service._session_factory() as session:
        url = session.get(LawRegistry, decisions[name]).target_url
    lawphil.fail[url.rsplit("/", 1)[-1]] = 404

    with pytest.raises(CollectionError):
        asyncio.run(service.collect(decisions[name]))
    assert elibrary.requested == []


# -- wiring -----------------------------------------------------------------------------------


def test_cli_collect_uses_the_fallback_and_prints_the_source(monkeypatch, settings, lawphil, elibrary, ra_10863, capsys):
    monkeypatch.setenv("TXDS_DATA_DIR", str(settings.data_dir))
    lawphil.fail[LAWPHIL_PAGE] = 404

    assert main(["collect", "RA 10863"], scraper=lawphil.scraper(), fallback_scraper=elibrary.scraper()) == 0
    out = capsys.readouterr().out
    assert "status=collected" in out and "source_key=elibrary" in out


class Closing:
    def __init__(self, log: list[str], name: str) -> None:
        self.log, self.name = log, name

    def close(self) -> None:
        self.log.append(self.name)

    async def scrape(self, url):  # never reached: the command below collects nothing
        raise AssertionError(url)


def test_cli_builds_and_closes_both_scrapers(monkeypatch, settings, decisions, capsys):
    from app import cli

    monkeypatch.setenv("TXDS_DATA_DIR", str(settings.data_dir))
    closed: list[str] = []
    monkeypatch.setattr(cli.LawphilScraper, "create", classmethod(lambda cls, *a, **k: Closing(closed, "lawphil")))
    monkeypatch.setattr(cli.ElibraryScraper, "create", classmethod(lambda cls, *a, **k: Closing(closed, "elibrary")))

    assert main(["collect", "no such identifier"]) == 1
    assert sorted(closed) == ["elibrary", "lawphil"]


def test_api_builds_and_closes_both_scrapers(monkeypatch, settings):
    from fastapi.testclient import TestClient

    from app import main as app_main

    closed: list[str] = []
    monkeypatch.setattr(app_main.LawphilScraper, "create", classmethod(lambda cls, *a, **k: Closing(closed, "lawphil")))
    monkeypatch.setattr(app_main.ElibraryScraper, "create", classmethod(lambda cls, *a, **k: Closing(closed, "elibrary")))

    with TestClient(app_main.create_app(settings=settings, api_token="t", shutdown_grace_seconds=0.1)):
        assert closed == []
    assert sorted(closed) == ["elibrary", "lawphil"]


def test_the_repository_refuses_an_unknown_source(session_factory, decisions):
    """source_key has no DB CHECK (migration 0008), so the one place that writes versions checks it."""
    from datetime import datetime, timezone

    from app.repositories.documents import DocumentRepository

    with session_factory() as session:
        repo = DocumentRepository(session)
        document = repo.document_for(decisions["RA 10863"], "t")
        with pytest.raises(ValueError, match="unknown source"):
            repo.add_version(
                document, 1, "p", [], source_url="u", fetched_at=datetime.now(timezone.utc), issued_date=None,
                content_hash="h", source_key="somewhere",
            )
