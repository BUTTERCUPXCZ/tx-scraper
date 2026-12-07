"""A small offline Lawphil: the registry holds five saved decisions, and a mock transport serves their pages."""
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.dto.registry_seed import RegistrySeed
from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient
from app.infrastructure.storage.raw_store import RawArtifactStore
from app.models import LawRegistry
from app.services.collection.collect_document import CollectDocumentService
from app.services.registry.seed import RegistrySeedService

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "lawphil_decisions"
ACT_FIXTURES = FIXTURES.parent / "lawphil_statutes"
# (G.R. number, year, month folder) of each saved page
SAVED_DECISIONS = [
    ("148263", 2009, "apr2009"),
    ("173931", 2009, "apr2009"),
    ("180046", 2009, "apr2009"),
    ("183905", 2009, "apr2009"),
    ("211972", 2015, "jul2015"),
]


def decision_url(number: str, year: int, month: str) -> str:
    return f"https://lawphil.net/judjuris/juri{year}/{month}/gr_{number}_{year}.html"


class FakeLawphil:
    """Serves saved pages by file name; `fail` maps a file name to a forced HTTP status."""

    def __init__(self) -> None:
        self.requested: list[str] = []
        self.fail: dict[str, int] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        name = url.rsplit("/", 1)[-1]
        if name in self.fail:
            return httpx.Response(self.fail[name])
        path = (ACT_FIXTURES if name.startswith("ra_") else FIXTURES) / name
        if not path.exists():
            return httpx.Response(404)
        return httpx.Response(200, content=path.read_bytes(), headers={"content-type": "text/html"})

    def scraper(self) -> LawphilScraper:
        http = httpx.Client(transport=httpx.MockTransport(self.handler))
        return LawphilScraper(ThrottledPageClient(http, 1.0, 0, sleep=lambda _: None))


@pytest.fixture
def lawphil() -> FakeLawphil:
    return FakeLawphil()


@pytest.fixture
def decisions(session_factory) -> dict[str, int]:
    """Registry with the five saved decisions plus one Act; returns identifier -> registry id."""
    entries = [
        {
            "source_key": "lawphil", "jurisdiction": "PH", "document_type": "decision",
            "identifier": f"G.R. No. {number}", "year": year, "category": "core_customs", "priority": "P1",
            "target_url": decision_url(number, year, month),
        }
        for number, year, month in SAVED_DECISIONS
    ]
    entries.append({
        "source_key": "lawphil", "jurisdiction": "PH", "document_type": "republic_act", "identifier": "RA 10863",
        "year": 2016, "category": "core_customs", "priority": "P0",
        "target_url": "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
    })
    RegistrySeedService(session_factory).seed(RegistrySeed.model_validate({
        "sources": [{"key": "lawphil", "name": "Lawphil", "base_url": "https://lawphil.net", "allowed_hosts": ["lawphil.net"]}],
        "entries": entries,
    }))
    with session_factory() as session:
        return {row.identifier: row.id for row in session.scalars(select(LawRegistry))}


@pytest.fixture
def collector(session_factory, settings, lawphil) -> CollectDocumentService:
    return CollectDocumentService(session_factory, lawphil.scraper(), RawArtifactStore(settings.raw_dir))
