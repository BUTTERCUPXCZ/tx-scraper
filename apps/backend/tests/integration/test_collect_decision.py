"""Milestone 2 exit gate, offline: collect a real saved Lawphil decision (CaseLens fixture GR 180046)
through the real adapter, with only the network replaced by a mock transport."""
import asyncio
import hashlib
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app.cli import main
from app.dto.registry_seed import RegistrySeed
from app.exceptions.collection import CollectionError
from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient
from app.infrastructure.storage.raw_store import RawArtifactStore
from app.models import Document, DocumentSection, DocumentVersion, LawRegistry, RawArtifact, ValidationResult
from app.services.collection.collect_document import DECISION_PARSER_VERSION, CollectDocumentService
from app.services.registry.seed import RegistrySeedService

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "lawphil_decisions"
PAGE = (FIXTURES / "gr_180046_2009.html").read_bytes()
URL_180046 = "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html"
URL_180047 = "https://lawphil.net/judjuris/juri2009/apr2009/gr_180047_2009.html"
FETCHED_AT = datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc)


def decision(number: str, url: str) -> dict:
    return {
        "source_key": "lawphil", "jurisdiction": "PH", "document_type": "decision", "identifier": f"G.R. No. {number}",
        "year": 2009, "category": "core_customs", "priority": "P1", "target_url": url,
    }


@pytest.fixture
def registry(session_factory) -> dict[str, int]:
    """Lawphil source, one Act and two decision entries; returns identifier -> registry id."""
    act = {
        "source_key": "lawphil", "jurisdiction": "PH", "document_type": "republic_act", "identifier": "RA 10863",
        "year": 2016, "category": "core_customs", "priority": "P0",
        "target_url": "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
    }
    seed = RegistrySeed.model_validate({
        "sources": [{"key": "lawphil", "name": "Lawphil", "base_url": "https://lawphil.net", "allowed_hosts": ["lawphil.net"]}],
        "entries": [act, decision("180046", URL_180046), decision("180047", URL_180047)],
    })
    RegistrySeedService(session_factory).seed(seed)
    with session_factory() as session:
        return {row.identifier: row.id for row in session.scalars(select(LawRegistry))}


def serving(*responses: httpx.Response):
    """A real LawphilScraper whose network answers with the given responses; records requested URLs."""
    queue = list(responses)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return queue.pop(0)

    client = ThrottledPageClient(httpx.Client(transport=httpx.MockTransport(handler)), 1.0, 3, sleep=lambda _: None)
    return LawphilScraper(client), seen


def html_page() -> httpx.Response:
    return httpx.Response(200, content=PAGE, headers={"content-type": "text/html"})


def service(session_factory, settings, scraper) -> CollectDocumentService:
    return CollectDocumentService(session_factory, scraper, RawArtifactStore(settings.raw_dir), clock=lambda: FETCHED_AT)


def counts(session_factory) -> dict[str, int]:
    with session_factory() as session:
        return {
            model.__tablename__: session.scalar(select(func.count()).select_from(model))
            for model in (RawArtifact, Document, DocumentVersion, DocumentSection)
        }


def test_collects_decision_with_original_bytes_provenance_and_ordered_blocks(session_factory, settings, registry):
    scraper, _ = serving(html_page())

    result = asyncio.run(service(session_factory, settings, scraper).collect(registry["G.R. No. 180046"]))

    assert result.status == "collected"
    assert result.raw_sha256 == hashlib.sha256(PAGE).hexdigest()
    with session_factory() as session:
        artifact = session.scalar(select(RawArtifact))
        version = session.get(DocumentVersion, result.version_id)
        document = session.get(Document, result.document_id)
        blocks = session.scalars(
            select(DocumentSection).where(DocumentSection.version_id == version.id).order_by(DocumentSection.ordinal)
        ).all()

    # Original bytes, byte for byte, and their hash.
    assert (settings.raw_dir / artifact.relative_path).read_bytes() == PAGE
    assert (artifact.sha256, artifact.byte_size, artifact.content_type) == (result.raw_sha256, len(PAGE), "text/html")
    # Provenance.
    assert (version.source_url, version.fetched_at, version.parser_version) == (URL_180046, FETCHED_AT, DECISION_PARSER_VERSION)
    assert version.issued_date == date(2009, 4, 2)
    assert version.legal_status == "unknown"
    assert document.current_version_id == version.id
    assert document.title.startswith("REVIEW CENTER ASSOCIATION OF THE PHILIPPINES")
    # Ordered blocks, in page order, covering the complete text.
    assert [b.ordinal for b in blocks] == list(range(1, len(blocks) + 1))
    kinds = [b.block_type for b in blocks]
    assert kinds[0] == "caption" and "ruling" in kinds and "footnote" in kinds and kinds[-1] == "footnote"
    assert kinds.index("ruling") < kinds.index("footnote") < kinds.index("opinion")
    assert blocks[2].content == "G.R. No. 180046 April 2, 2009"
    assert version.full_text == "\n".join(b.content for b in blocks)
    opinion_blocks = [b for b in blocks if b.block_type == "opinion"]
    assert opinion_blocks[0].title_path == ["concurring opinion", "BRION"]


def test_collecting_the_same_page_again_is_unchanged(session_factory, settings, registry):
    scraper, _ = serving(html_page(), html_page())
    collector = service(session_factory, settings, scraper)

    first = asyncio.run(collector.collect(registry["G.R. No. 180046"]))
    before = counts(session_factory)
    second = asyncio.run(collector.collect(registry["G.R. No. 180046"]))

    assert second.status == "unchanged"
    assert second.version_id == first.version_id
    assert counts(session_factory) == before


def check_outcomes(session_factory, version_id) -> dict[str, str]:
    with session_factory() as session:
        rows = session.scalars(select(ValidationResult).where(ValidationResult.version_id == version_id))
        return {row.check_key: row.outcome for row in rows}


def test_collected_decision_records_every_check(session_factory, settings, registry):
    scraper, _ = serving(html_page())
    result = asyncio.run(service(session_factory, settings, scraper).collect(registry["G.R. No. 180046"]))

    assert result.failed_checks == ()
    assert check_outcomes(session_factory, result.version_id) == {
        "layout": "pass", "identity": "pass", "extraction": "pass", "decision_structure": "pass",
        "coverage": "not_checked", "fidelity": "not_checked", "metadata": "pass", "integrity": "pass",
    }


def test_wrong_gr_number_is_quarantined_with_evidence_and_never_current(session_factory, settings, registry):
    scraper, _ = serving(html_page(), html_page())  # Lawphil serves the 180046 page at the 180047 address
    collector = service(session_factory, settings, scraper)

    result = asyncio.run(collector.collect(registry["G.R. No. 180047"]))

    assert (result.status, result.failed_checks) == ("quarantined", ("identity",))
    with session_factory() as session:
        document = session.get(Document, result.document_id)
        assert document.current_version_id is None
        evidence = session.scalar(select(ValidationResult.evidence_json).where(ValidationResult.check_key == "identity"))
    assert evidence == {"expected": "180047", "observed": ["180046"]}
    assert counts(session_factory)["document_sections"] > 0  # blocks kept for inspection

    again = asyncio.run(collector.collect(registry["G.R. No. 180047"]))
    assert (again.status, again.version_id, again.failed_checks) == ("quarantined", result.version_id, ("identity",))


def test_unreadable_page_is_quarantined_as_unknown_layout(session_factory, settings, registry):
    maintenance = httpx.Response(200, content=b"<html><body>Maintenance</body></html>", headers={"content-type": "text/html"})
    scraper, _ = serving(maintenance)

    result = asyncio.run(service(session_factory, settings, scraper).collect(registry["G.R. No. 180046"]))

    assert (result.status, result.failed_checks) == ("quarantined", ("layout",))
    outcomes = check_outcomes(session_factory, result.version_id)
    assert outcomes["layout"] == "fail" and outcomes["identity"] == "not_checked"
    assert counts(session_factory)["document_sections"] == 0


def test_disallowed_redirect_persists_nothing(session_factory, settings, registry):
    scraper, seen = serving(httpx.Response(302, headers={"location": "https://evil.com/judjuris/x.html"}))

    with pytest.raises(CollectionError) as error:
        asyncio.run(service(session_factory, settings, scraper).collect(registry["G.R. No. 180046"]))

    assert error.value.code == "url_not_allowed"
    assert seen == [URL_180046]
    assert set(counts(session_factory).values()) == {0}


@pytest.mark.parametrize(
    "response, code",
    [
        (httpx.Response(404), "not_found"),
        (httpx.Response(200, content=b"%PDF-1.7", headers={"content-type": "application/pdf"}), "unexpected_content_type"),
    ],
)
def test_unusable_responses_persist_nothing(session_factory, settings, registry, response, code):
    scraper, _ = serving(response)

    with pytest.raises(CollectionError) as error:
        asyncio.run(service(session_factory, settings, scraper).collect(registry["G.R. No. 180046"]))

    assert error.value.code == code
    assert set(counts(session_factory).values()) == {0}


def test_disabled_and_unknown_entries_are_refused(session_factory, settings, registry):
    with session_factory.begin() as session:
        session.get(LawRegistry, registry["G.R. No. 180046"]).enabled = False
    scraper, seen = serving()
    collector = service(session_factory, settings, scraper)

    for registry_id, code in ((registry["G.R. No. 180046"], "registry_entry_disabled"), (9999, "unknown_registry_entry")):
        with pytest.raises(CollectionError) as error:
            asyncio.run(collector.collect(registry_id))
        assert error.value.code == code
    assert seen == []


def test_cli_collect_by_identifier(settings, session_factory, registry, monkeypatch, capsys):
    monkeypatch.setenv("TXDS_DATA_DIR", str(settings.data_dir))
    scraper, _ = serving(html_page())

    assert main(["collect", "G.R. No. 180046"], scraper=scraper) == 0
    assert "status=collected" in capsys.readouterr().out
    assert main(["collect", "G.R. No. 999"], scraper=scraper) == 1
