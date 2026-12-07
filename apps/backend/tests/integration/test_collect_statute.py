"""Milestone 4 exit gate, offline: Acts collected through the real adapter from saved Lawphil pages, every docs/08
check recorded; pages or parsers that go wrong are quarantined with evidence instead of becoming current."""
import asyncio
import dataclasses

import httpx
import pytest
from sqlalchemy import select

from app.cli import main
from app.dto.registry_seed import RegistrySeed
from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
from app.infrastructure.scrapers.lawphil.html_parser import LawphilCaseParser
from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient
from app.infrastructure.scrapers.lawphil.statute_parser import LawphilStatuteParser, StatuteDocument
from app.infrastructure.storage.raw_store import RawArtifactStore
from app.repositories.catalog import CatalogRepository
from app.repositories.reviews import ReviewRepository
from app.models import Document, DocumentSection, DocumentVersion, LawRegistry, ValidationResult
from app.services.collection.collect_document import CollectDocumentService
from app.services.registry.seed import RegistrySeedService

ACTS = {  # identifier: (fixture file, sections the Act itself has — EXPECTED.md)
    "RA 3720": ("ra_3720_1963", 34), "RA 6969": ("ra_6969_1990", 20), "RA 7394": ("ra_7394_1992", 173),
    "RA 8293": ("ra_8293_1997", 241), "RA 8424": ("ra_8424_1997", 300), "RA 9165": ("ra_9165_2002", 102),
    "RA 10863": ("ra_10863_2016", 315), "RA 12066": ("ra_12066_2024", 35),
}


def act_url(name: str) -> str:
    return f"https://lawphil.net/statutes/repacts/ra{name.rsplit('_', 1)[1]}/{name}.html"


@pytest.fixture
def acts(session_factory, decisions) -> dict[str, int]:
    """The decisions registry (conftest) plus the 8 fixture Acts; returns identifier -> registry id."""
    entries = [
        {
            "source_key": "lawphil", "jurisdiction": "PH", "document_type": "republic_act", "identifier": identifier,
            "year": int(name.rsplit("_", 1)[1]), "category": "core_customs", "priority": "P0", "target_url": act_url(name),
        }
        for identifier, (name, _) in ACTS.items()
        if identifier != "RA 10863"  # already in the shared registry
    ]
    RegistrySeedService(session_factory).seed(RegistrySeed.model_validate({
        "sources": [{"key": "lawphil", "name": "Lawphil", "base_url": "https://lawphil.net", "allowed_hosts": ["lawphil.net"]}],
        "entries": entries,
    }))
    with session_factory() as session:
        return {row.identifier: row.id for row in session.scalars(select(LawRegistry))}


def outcomes(session_factory, version_id) -> dict[str, str]:
    with session_factory() as session:
        rows = session.scalars(select(ValidationResult).where(ValidationResult.version_id == version_id))
        return {row.check_key: row.outcome for row in rows}


def evidence(session_factory, version_id, key) -> dict:
    with session_factory() as session:
        return session.scalar(
            select(ValidationResult.evidence_json).where(
                ValidationResult.version_id == version_id, ValidationResult.check_key == key
            )
        )


@pytest.mark.parametrize("identifier", ACTS)
def test_every_fixture_act_is_collected_and_passes_every_blocking_check(session_factory, collector, acts, identifier):
    result = asyncio.run(collector.collect(acts[identifier]))

    assert (result.status, result.failed_checks) == ("collected", ())
    checks = outcomes(session_factory, result.version_id)
    assert checks == {
        "layout": "pass", "identity": "pass", "extraction": "pass", "coverage": "pass",
        "fidelity": "pass", "metadata": "pass", "integrity": "pass",
    }
    with session_factory() as session:
        version = session.get(DocumentVersion, result.version_id)
        assert session.get(Document, result.document_id).current_version_id == version.id
        assert version.parser_version == "lawphil-statute/2"
        sections = session.scalars(
            select(DocumentSection).where(DocumentSection.version_id == version.id).order_by(DocumentSection.ordinal)
        ).all()
    assert sum(s.block_type == "section" for s in sections) == ACTS[identifier][1]
    assert version.full_text == "\n".join(s.content for s in sections)


def test_ra_8424_has_no_approval_line_but_takes_its_date_from_the_heading(session_factory, collector, acts):
    result = asyncio.run(collector.collect(acts["RA 8424"]))
    assert outcomes(session_factory, result.version_id)["metadata"] == "pass"


def test_ra_10863_through_the_cli_batch(settings, session_factory, acts, lawphil, monkeypatch, capsys):
    """The milestone 4 exit gate: `batch "RA 10863"` collects the Customs Modernization and Tariff Act."""
    monkeypatch.setenv("TXDS_DATA_DIR", str(settings.data_dir))

    assert main(["batch", "RA 10863"], scraper=lawphil.scraper()) == 0

    assert "job 1 completed: 1/1 done, 1 succeeded (collected=1)" in capsys.readouterr().out
    with session_factory() as session:
        document = session.scalar(select(Document).where(Document.registry_id == acts["RA 10863"]))
        version = session.get(DocumentVersion, document.current_version_id)
    assert document.title == "AN ACT MODERNIZING THE CUSTOMS AND TARIFF ADMINISTRATION"
    assert str(version.issued_date) == "2016-05-30"


def test_wrong_act_at_the_address_is_quarantined(session_factory, collector, acts, lawphil):
    lawphil.fail.clear()
    original = lawphil.handler

    def swap(request: httpx.Request) -> httpx.Response:  # Lawphil serves RA 6969's page at RA 3720's address
        if request.url.path.endswith("ra_3720_1963.html"):
            request = httpx.Request("GET", act_url("ra_6969_1990"))
        return original(request)

    lawphil.handler = swap
    collector = CollectDocumentService(session_factory, lawphil.scraper(), collector._raw_store)

    result = asyncio.run(collector.collect(acts["RA 3720"]))

    assert (result.status, result.failed_checks) == ("quarantined", ("identity",))
    assert evidence(session_factory, result.version_id, "identity") == {"expected": "3720", "observed": ["6969"]}
    with session_factory() as session:
        assert session.get(Document, result.document_id).current_version_id is None


class DropsOneSection(LawphilStatuteParser):
    """A parser bug: one section silently merged into the previous one."""

    def parse(self, html, url) -> StatuteDocument:
        doc = super().parse(html, url)
        units = list(doc.units)
        at = next(i for i, u in enumerate(units) if u.kind == "section" and u.number == 5)
        units[at - 1] = dataclasses.replace(units[at - 1], text=units[at - 1].text + "\n" + units[at].text)
        del units[at]
        return dataclasses.replace(doc, units=tuple(units))


class ChangesADigit(LawphilStatuteParser):
    """A parser bug: one number in the legal text altered (fifteen (15) days -> (16))."""

    def parse(self, html, url) -> StatuteDocument:
        doc = super().parse(html, url)
        last = doc.units[-1] if doc.units[-1].kind == "section" else doc.sections[-1]
        index = doc.units.index(last)
        units = list(doc.units)
        units[index] = dataclasses.replace(last, text=last.text.replace("(15)", "(16)", 1))
        assert units[index].text != last.text
        return dataclasses.replace(doc, units=tuple(units))


@pytest.mark.parametrize("parser, failing", [(DropsOneSection(), "coverage"), (ChangesADigit(), "fidelity")])
def test_parser_bugs_are_caught_by_the_independent_checks(session_factory, settings, acts, lawphil, parser, failing):
    collector = CollectDocumentService(
        session_factory, lawphil.scraper(), RawArtifactStore(settings.raw_dir), statute_parser=parser
    )

    result = asyncio.run(collector.collect(acts["RA 12066"]))

    assert (result.status, result.failed_checks) == ("quarantined", (failing,))
    assert evidence(session_factory, result.version_id, failing)["first_difference_at"] >= 0


class DropsAFootnote(LawphilCaseParser):
    def parse(self, html, url):
        case = super().parse(html, url)
        return dataclasses.replace(case, footnotes=case.footnotes[:-1])


def test_decision_with_a_marker_but_no_footnote_is_quarantined(session_factory, settings, decisions, lawphil):
    collector = CollectDocumentService(
        session_factory, lawphil.scraper(), RawArtifactStore(settings.raw_dir), parser=DropsAFootnote()
    )

    result = asyncio.run(collector.collect(decisions["G.R. No. 180046"]))

    assert (result.status, result.failed_checks) == ("quarantined", ("decision_structure",))
    assert evidence(session_factory, result.version_id, "decision_structure") == {
        "markers_without_footnote": {"decision": ["42"]}
    }


def test_quarantined_item_in_a_batch(settings, session_factory, acts, lawphil, monkeypatch, capsys):
    monkeypatch.setenv("TXDS_DATA_DIR", str(settings.data_dir))
    original = lawphil.handler
    lawphil.handler = lambda r: original(httpx.Request("GET", act_url("ra_6969_1990"))) if "3720" in r.url.path else original(r)

    assert main(["batch", "RA 3720", "RA 12066"], scraper=lawphil.scraper()) == 1

    out = capsys.readouterr().out
    assert "RA 3720: quarantined failed_checks: identity" in out
    assert "job 1 partial_failed: 2/2 done, 1 succeeded (collected=1 quarantined=1)" in out


class CorruptingStore(RawArtifactStore):
    """Disk returns different bytes than were written (bit rot, tampering)."""

    def read(self, relative_path: str) -> bytes:
        return super().read(relative_path) + b" "


def test_stored_bytes_that_read_back_differently_are_quarantined(session_factory, settings, acts, lawphil):
    collector = CollectDocumentService(session_factory, lawphil.scraper(), CorruptingStore(settings.raw_dir))

    result = asyncio.run(collector.collect(acts["RA 6969"]))

    assert (result.status, result.failed_checks) == ("quarantined", ("integrity",))
    assert evidence(session_factory, result.version_id, "integrity")["expected"] == result.raw_sha256


def test_act_page_without_sections_is_quarantined(session_factory, settings, acts):
    page = ("<html><body><blockquote><p>[ REPUBLIC ACT NO. 6969, October 26, 1990 ]</p><p>Text withdrawn.</p>"
            "<a class='id'>The Lawphil Project</a></blockquote></body></html>").encode()
    scraper = LawphilScraper(ThrottledPageClient(
        httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=page, headers={"content-type": "text/html"}))),
        1.0, 0, sleep=lambda _: None,
    ))
    result = asyncio.run(CollectDocumentService(session_factory, scraper, RawArtifactStore(settings.raw_dir)).collect(acts["RA 6969"]))

    assert (result.status, result.failed_checks) == ("quarantined", ("extraction",))


def test_collecting_again_reruns_checks_made_by_an_older_validator(session_factory, collector, acts):
    """A version quarantined by an older checker is re-checked when collected again; the old run stays as history,
    and the version becomes current once the new run passes."""
    first = asyncio.run(collector.collect(acts["RA 10863"]))
    with session_factory.begin() as session:  # as if checker /1 had wrongly failed coverage
        for row in session.scalars(select(ValidationResult).where(ValidationResult.version_id == first.version_id)):
            row.validator_version = "tx-validate/1"
            if row.check_key == "coverage":
                row.outcome = "fail"
        session.get(Document, first.document_id).current_version_id = None

    again = asyncio.run(collector.collect(acts["RA 10863"]))

    assert (again.status, again.version_id, again.failed_checks) == ("collected", first.version_id, ())
    with session_factory() as session:
        assert session.get(Document, first.document_id).current_version_id == first.version_id
        runs = session.execute(
            select(ValidationResult.validator_version, ValidationResult.outcome)
            .where(ValidationResult.version_id == first.version_id, ValidationResult.check_key == "coverage")
            .order_by(ValidationResult.id)
        ).all()
    assert runs == [("tx-validate/1", "fail"), ("tx-validate/3", "pass")]  # history kept, newest run decides
    with session_factory() as session:  # every reader sees only the newest run
        catalog, reviews = CatalogRepository(session), ReviewRepository(session)
        assert catalog.failed_checks([first.version_id]) == {}
        assert {r.validator_version for r in catalog.validations(first.version_id)} == {"tx-validate/3"}
        assert {r.validator_version for r in reviews.checks(first.version_id)} == {"tx-validate/3"}
    assert asyncio.run(collector.collect(acts["RA 10863"])).status == "unchanged"  # same checker: no third run
