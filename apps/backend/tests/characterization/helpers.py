# Copied from CaseLens backend/tests/helpers.py @ f6b28a5 (2026-10-29). Changes: only `read_fixture_html` kept; fixture path.
from pathlib import Path

from app.infrastructure.scrapers.lawphil.html_decoding import decode_html

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "lawphil_decisions"


def read_fixture_html(name: str) -> str:
    """A saved Lawphil page, decoded the way production decodes it (windows-1252, not lossy UTF-8)."""
    return decode_html((FIXTURES / name).read_bytes(), "text/html")
