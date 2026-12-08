"""E-Library Act parser against the saved RA 10863 page (tests/fixtures/elibrary_statutes/EXPECTED.md) and small
synthetic pages for the edge rules."""
import re
from datetime import date
from functools import cache
from pathlib import Path

import pytest
from selectolax.lexbor import LexborHTMLParser

from app.infrastructure.scrapers.elibrary.statute_parser import (
    PARSER_VERSION,
    ElibraryStatuteParser,
    StatuteDocument,
    StatuteLayoutError,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "elibrary_statutes"
URL = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"


def html_of(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_bytes().decode("utf-8")  # the page declares UTF-8


@cache
def ra_10863() -> StatuteDocument:
    return ElibraryStatuteParser().parse(html_of("ra_10863_2016"), URL)


def by_number(doc: StatuteDocument) -> dict[int, list]:
    out: dict[int, list] = {}
    for unit in doc.sections:
        out.setdefault(unit.number, []).append(unit)
    return out


def test_parser_version():
    assert PARSER_VERSION == "elibrary-statute/1"


def test_identity_date_layout_and_gold_section_count():
    doc = ra_10863()
    assert (doc.act_number, doc.approved_date, doc.layout) == ("10863", date(2016, 5, 30), "bracketed")
    assert doc.title == "AN ACT MODERNIZING THE CUSTOMS AND TARIFF ADMINISTRATION"
    assert (len(doc.sections), doc.sections[0].label, doc.sections[-1].label) == (315, "SECTION 100", "SEC. 1805")


def test_numbering_jumps_only_where_a_new_title_starts():
    previous = None
    for unit in ra_10863().sections:
        if previous is not None and unit.number != previous.number + 1:
            assert unit.title_path[:1] != previous.title_path[:1], (previous.label, unit.label)
        previous = unit
    assert len({u.number for u in ra_10863().sections}) == 315  # no number twice


def test_headings_from_one_center_block_build_the_hierarchy():
    first = ra_10863().sections[0]
    assert first.title_path == ("TITLE I PRELIMINARY PROVISIONS", "CHAPTER 1 SHORT TITLE")
    assert first.text.startswith('SECTION 100. Short Title. — This Act shall be known as the "Customs Modernization')


@pytest.mark.parametrize("number", [405, 821, 1145])
def test_sections_glued_into_the_previous_piece_are_split(number):
    sections = by_number(ra_10863())
    assert len(sections[number]) == 1
    assert sections[number][0].text.startswith(f"SEC. {number}. ")
    assert not re.search(rf"SEC\. {number}\.", sections[number - 1][0].text)


@pytest.mark.parametrize(
    "number, label, start",
    [
        (701, "SEC. 701", "SEC. 701, Transaction Value System – Method One."),
        (1105, "SEC, 1105", "SEC, 1105. Implementing Rules and Regulations."),
        (1802, "SEC 1802", "SEC 1802. Saving Clause."),
    ],
)
def test_misprinted_labels_open_their_section_and_are_kept_as_printed(number, label, start):
    [unit] = by_number(ra_10863())[number]
    assert unit.label == label and unit.text.startswith(start)


def test_heading_printed_without_a_space_is_still_a_heading():
    """`<center>CHAPTER4<br><br>STORES</center>` (Lawphil prints `CHAPTER 4`): kept as printed, never glued to SEC. 817."""
    sections = by_number(ra_10863())
    assert "STORES" not in sections[817][0].text
    assert sections[818][0].title_path[-1] == "CHAPTER4 STORES"
    assert sum(u.kind == "heading" for u in ra_10863().units) == 61  # as many as the Lawphil page of the same Act


def test_no_heading_line_is_left_inside_a_section():
    heading_line = re.compile(r"^(BOOK|PART|TITLE|SUBTITLE|CHAPTER|ARTICLE)\s*([IVXLCDM]+|\d+)$")
    inside = [(u.label, line) for u in ra_10863().sections for line in u.text.split("\n")[1:] if heading_line.match(line)]
    assert inside == []


def test_caption_keeps_the_page_citation_and_enacting_clause():
    caption = ra_10863().units[0]
    assert caption.kind == "caption"
    assert caption.text.split("\n")[:3] == [
        "H. No. 5525 S. No. 2968; 112 OG No. 31, 4787 (August 1, 2016)",
        "[ REPUBLIC ACT NO. 10863, May 30, 2016 ]",
        "AN ACT MODERNIZING THE CUSTOMS AND TARIFF ADMINISTRATION",
    ]
    assert "Be it enacted by the Senate and House of Representatives" in caption.text


def test_attestation_follows_the_last_section():
    doc = ra_10863()
    assert doc.units[-1].kind == "attestation"
    assert doc.sections[-1].text.endswith("in a newspaper of general circulation.")
    for name in ("FRANKLIN M. DRILON", "FELICIANO BELMONTE JR.", "BENIGNO S. AQUINO III"):
        assert name in doc.units[-1].text


def test_no_text_is_lost_or_invented():
    """Every character of the content block, whitespace aside, is in the output in order. The source side is plain
    DOM text of the page as a browser parses it (minus the printer-friendly link): independent of the parser's walk."""
    main = LexborHTMLParser(html_of("ra_10863_2016")).css_first("div.single_content")
    for node in main.css("script, style"):
        node.decompose()
    source = main.text().replace("View printer friendly version", "", 1)
    output = "".join(unit.text for unit in ra_10863().units)
    assert re.sub(r"\s+", "", output) == re.sub(r"\s+", "", source)


def test_site_chrome_never_reaches_the_text():
    text = "\n".join(unit.text for unit in ra_10863().units)
    for chrome in ("View printer friendly", "Supreme Court E-Library", "Foreign Supreme Courts", "Information At Your"):
        assert chrome not in text


# -- synthetic pages for edge rules -----------------------------------------------------------


def page(body: str, caption: str = "<H2>[ REPUBLIC ACT NO. 99, January 2, 2020 ]</H2>") -> str:
    return (
        "<html><body><div id='left'><div class='single_content'>"
        "<div align='right'><a href='x'>View printer friendly version</a></div>"
        f"<CENTER>{caption}<H3>AN ACT</H3></CENTER><div align='JUSTIFY'>{body}</div>"
        "</div></div><div id='credits'>&copy; Supreme Court E-Library</div></body></html>"
    )


def parse(html: str) -> StatuteDocument:
    return ElibraryStatuteParser().parse(html, URL)


@pytest.mark.parametrize(
    "html",
    [
        "<html><body><p>SECTION 1. x</p></body></html>",  # no content block
        page("SECTION 1. x", caption="<H2>[ EXECUTIVE ORDER NO. 1, January 2, 2020 ]</H2>"),  # not an Act
    ],
)
def test_unknown_layouts_are_refused_not_guessed(html):
    with pytest.raises(StatuteLayoutError) as error:
        parse(html)
    assert error.value.code == "unknown_layout"


def test_pieces_split_at_blank_lines_and_single_breaks_stay_line_breaks():
    doc = parse(page("SECTION 1. First line,<br>second line.<br><br>SEC. 2. Next."))
    assert [u.text for u in doc.sections] == ["SECTION 1. First line,\nsecond line.", "SEC. 2. Next."]


def test_a_comma_closed_label_counts_only_for_the_next_number():
    doc = parse(page("SEC. 1. A.<br><br>SEC. 5, as amended, applies.<br><br>SEC. 2, Next. – B."))
    assert [u.label for u in doc.sections] == ["SEC. 1", "SEC. 2"]
    assert doc.sections[0].text == "SEC. 1. A.\nSEC. 5, as amended, applies."


@pytest.mark.parametrize("word", ["PARTIES", "TITLED", "CHAPTERS"])
def test_words_that_start_like_a_level_are_not_headings(word):
    doc = parse(page(f"SEC. 1. x.<br><br><center>{word}</center><br>SEC. 2. y."))
    assert not any(u.kind == "heading" for u in doc.units)


def test_center_with_several_headings_gives_one_heading_unit_each():
    doc = parse(page("<center>TITLE I<br><br>GENERAL<br><br>CHAPTER 1<br><br>SCOPE</center><br>SEC. 1. x."))
    assert [u.text for u in doc.units if u.kind == "heading"] == ["TITLE I\nGENERAL", "CHAPTER 1\nSCOPE"]
    assert doc.sections[0].title_path == ("TITLE I GENERAL", "CHAPTER 1 SCOPE")
