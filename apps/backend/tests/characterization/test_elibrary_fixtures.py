"""The E-Library fixtures are the source's original bytes: any edit (editor re-encoding, line-ending conversion)
would make the parser tests prove nothing about the real page."""
import hashlib
from pathlib import Path

import pytest

from app.infrastructure.scrapers.elibrary.url_policy import check_elibrary_url

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "elibrary_statutes"


def _manifest() -> list[list[str]]:
    lines = (FIXTURES / "MANIFEST.txt").read_text(encoding="utf-8").splitlines()
    return [line.split() for line in lines if line.strip() and not line.startswith("#")]


@pytest.mark.parametrize("name, sha256, size, _fetched_at, url", _manifest())
def test_fixture_is_unmodified_and_from_an_allowed_address(name, sha256, size, _fetched_at, url):
    data = (FIXTURES / name).read_bytes()
    assert len(data) == int(size)
    assert hashlib.sha256(data).hexdigest() == sha256
    assert check_elibrary_url(url) == url
