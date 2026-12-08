"""RA 10863 from both sources, section by section (docs/SPEC-elibrary-fallback.md, success criterion 3).

The two pages are different typings of the same Act, so they are compared with whitespace removed and the label word
set aside (Lawphil prints `Section 101.`, the E-Library `SEC. 101.`). Every remaining difference is a printing slip on
one site, listed below and in tests/fixtures/elibrary_statutes/EXPECTED.md. An unlisted difference fails, and so does a
listed one that no longer occurs. Neither site is treated as the correct text: each version keeps its own page's text.
"""
import re
from functools import cache
from pathlib import Path

import pytest

from app.infrastructure.scrapers.elibrary.statute_parser import ElibraryStatuteParser
from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.infrastructure.scrapers.lawphil.statute_parser import LawphilStatuteParser, StatuteDocument

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_LABEL = re.compile(r"^(?:Section|SECTION|SEC[.,]?|Sec\.)\s*\d+\s*[.,]?")

# section number: (Lawphil text, E-Library text), whitespace removed; each fragment occurs once in its section.
KNOWN_DIFFERENCES = {
    102: ("Bureau;r(ee)", "Bureau;(ee)"),
    407: ("Filing.–", "Filing..–"),
    420: ("Examination.–", "Examination..–"),
    421: ("Goods.–In", "Goods.,–In"),
    439: ("Shipment.–", "Shipment–"),
    503: ("Origin.–", "Origin..–"),
    809: ("CBWs.–", "CBWs.––"),
    1119: ("toanunknown", "toan.unknown"),
    1228: ("internationalhestpractices", "internationalBestpractices"),
}
SHARED_CAPTION_LINES = [
    "[ REPUBLIC ACT NO. 10863, May 30, 2016 ]",
    "AN ACT MODERNIZING THE CUSTOMS AND TARIFF ADMINISTRATION",
    "Be it enacted by the Senate and House of Representatives of the Philippines in Congress assembled:",
]


@cache
def lawphil() -> StatuteDocument:
    html = decode_html((FIXTURES / "lawphil_statutes" / "ra_10863_2016.html").read_bytes(), "text/html")
    return LawphilStatuteParser().parse(html, "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html")


@cache
def elibrary() -> StatuteDocument:
    html = (FIXTURES / "elibrary_statutes" / "ra_10863_2016.html").read_bytes().decode("utf-8")
    return ElibraryStatuteParser().parse(html, "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014")


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def body(text: str) -> str:
    return squash(_LABEL.sub("", text, count=1))


def test_same_act_same_sections_in_the_same_order():
    assert (lawphil().act_number, lawphil().title, lawphil().approved_date) == (
        elibrary().act_number, elibrary().title, elibrary().approved_date,
    )
    assert [u.number for u in lawphil().sections] == [u.number for u in elibrary().sections]


@pytest.mark.parametrize("index", range(315))
def test_section_text_matches_apart_from_listed_slips(index):
    ours, theirs = lawphil().sections[index], elibrary().sections[index]
    a, b = body(ours.text), body(theirs.text)
    if ours.number in KNOWN_DIFFERENCES:
        lawphil_text, elibrary_text = KNOWN_DIFFERENCES[ours.number]
        assert a.count(lawphil_text) == 1 and b.count(elibrary_text) == 1, "listed slip no longer occurs"
        assert a != b
        a = a.replace(lawphil_text, elibrary_text)
    assert a == b, f"unlisted difference in section {ours.number}"


def test_every_listed_slip_is_documented_in_expected_md():
    expected = (FIXTURES / "elibrary_statutes" / "EXPECTED.md").read_text(encoding="utf-8")
    for number in KNOWN_DIFFERENCES:
        assert re.search(rf"^\| {number} \|", expected, re.M), number


def test_headings_and_attestation_match_once_whitespace_is_ignored():
    """Covers the `CHAPTER4` / `CHAPTER 4` slip: the same characters, one space apart."""
    for kind in ("heading", "attestation"):
        assert [squash(u.text) for u in lawphil().units if u.kind == kind] == [
            squash(u.text) for u in elibrary().units if u.kind == kind
        ], kind


def test_captions_share_the_act_lines_and_keep_their_own_preamble():
    lawphil_lines, elibrary_lines = lawphil().units[0].text.split("\n"), elibrary().units[0].text.split("\n")
    assert lawphil_lines[-3:] == elibrary_lines[-3:] == SHARED_CAPTION_LINES
    assert lawphil_lines[:-3] == [
        "Sixteenth Congress",
        "Third Regular Session",
        "Begun and held in Metro Manila, on Monday, the twenty-seventh day of July, two thousand fifteen.",
    ]
    assert elibrary_lines[:-3] == ["H. No. 5525 S. No. 2968; 112 OG No. 31, 4787 (August 1, 2016)"]
