"""Statute parser against the 8 saved Lawphil Act pages (tests/fixtures/lawphil_statutes/EXPECTED.md) and small
synthetic pages for the edge rules."""
import re
from datetime import date
from functools import cache
from pathlib import Path

import pytest
from selectolax.lexbor import LexborHTMLParser

from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.infrastructure.scrapers.lawphil.statute_parser import (
    LawphilStatuteParser,
    StatuteDocument,
    StatuteLayoutError,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "lawphil_statutes"

# file: (act number, approved, layout, own sections, first label, last label) — EXPECTED.md
EXPECTED = {
    "ra_3720_1963": ("3720", date(1963, 6, 22), "plain", 34, "Section 1", "Section 34"),
    "ra_6969_1990": ("6969", date(1990, 10, 26), "plain", 20, "Section 1", "Section 20"),
    "ra_7394_1992": ("7394", date(1992, 4, 13), "plain", 173, "Article 1", "Article 173"),
    "ra_8293_1997": ("8293", date(1997, 6, 6), "plain", 241, "Section 1", "Section 241"),
    "ra_8424_1997": ("8424", date(1997, 12, 11), "plain", 300, "Section 1", "Section 292"),
    "ra_9165_2002": ("9165", date(2002, 6, 7), "plain", 102, "Section 1", "Section 102"),
    "ra_10863_2016": ("10863", date(2016, 5, 30), "bracketed", 315, "Section 100", "Section 1805"),
    "ra_12066_2024": ("12066", date(2024, 11, 8), "bracketed", 35, "Section 1", "Section 35"),
}


def html_of(name: str) -> str:
    return decode_html((FIXTURES / f"{name}.html").read_bytes(), "text/html")


@cache
def parsed(name: str) -> StatuteDocument:
    return LawphilStatuteParser().parse(html_of(name), f"https://lawphil.net/statutes/repacts/x/{name}.html")


def labels(doc: StatuteDocument) -> dict[str, list]:
    out: dict[str, list] = {}
    for unit in doc.sections:
        out.setdefault(unit.label, []).append(unit)
    return out


@pytest.mark.parametrize("name", EXPECTED)
def test_identity_date_layout_and_gold_section_counts(name):
    number, approved, layout, count, first, last = EXPECTED[name]
    doc = parsed(name)
    assert (doc.act_number, doc.approved_date, doc.layout) == (number, approved, layout)
    assert (len(doc.sections), doc.sections[0].label, doc.sections[-1].label) == (count, first, last)
    assert doc.units[0].kind == "caption" and doc.title


@pytest.mark.parametrize("name", EXPECTED)
def test_no_text_is_lost_or_invented(name):
    """Every character of the Act block (minus watermarks and footer), whitespace aside, is in the output, in order.
    The source side is plain DOM text of the page as a browser parses it: independent of the parser's walk."""
    main = LexborHTMLParser(html_of(name)).css_first("blockquote")
    for node in main.css("cite, script, style"):
        node.decompose()
    source = main.text()
    source = source[: source.index("The Lawphil Project")]
    output = "".join(unit.text for unit in parsed(name).units)
    assert re.sub(r"\s+", "", output) == re.sub(r"\s+", "", source)


@pytest.mark.parametrize("name", EXPECTED)
def test_watermarks_and_footer_never_reach_the_text(name):
    text = "\n".join(unit.text for unit in parsed(name).units)
    for mark in ("Lawphil Project", "1avvphil", "ℒαwρhi", "lawphi1", "LaW㏗iL", "1aшphi1", "7!ᕼdMᗄ7"):
        assert mark not in text


@pytest.mark.parametrize("name", EXPECTED)
def test_numbering_jumps_only_where_the_hierarchy_says_so(name):
    """docs/08: gaps are checked per run. A number that is not previous + 1 must start a new Title (RA 10863) or
    restart at 1 under a new hierarchy (RA 8424's appended Code)."""
    previous = None
    for unit in parsed(name).sections:
        if previous is not None and unit.number != previous.number + 1:
            assert unit.title_path[:1] != previous.title_path[:1], (previous.label, unit.label)
        previous = unit


def test_ra_8424_repeated_labels_are_kept_apart_by_hierarchy():
    first, second = labels(parsed("ra_8424_1997"))["Section 1"]
    assert first.title_path == () and "Tax Reform Act of 1997" in first.text
    assert second.title_path == ("TITLE I ORGANIZATION AND FUNCTION OF THE BUREAU OF INTERNAL REVENUE",)
    assert "National Internal Revenue Code of 1997" in second.text


def test_ra_10863_sections_glued_into_a_paragraph_are_split():
    by_label = labels(parsed("ra_10863_2016"))
    for label in ("SEC. 405", "SEC. 821", "SEC. 1145", "SEC. 1205"):
        assert len(by_label[label]) == 1 and by_label[label][0].text.startswith(label + ".")
    assert by_label["SEC. 1145"][0].text.startswith("SEC. 1145. Disposition of Goods Injurious to Public Health.")
    assert by_label["Section 1144"][0].text.endswith("auction upon notice as shall be deemed to be reasonable.")
    assert by_label["Section 100"][0].title_path == ("TITLE I PRELIMINARY PROVISIONS", "CHAPTER 1 SHORT TITLE")


def test_ra_12066_quoted_amendments_stay_inside_the_amending_section():
    doc = parsed("ra_12066_2024")
    first = doc.sections[0]
    assert first.text.startswith("Section 1. Section 27(A) of the National Internal Revenue Code")
    assert '"Section 27. Rates of Income Tax on Domestic Corporations.' in first.text
    assert [u.number for u in doc.sections] == list(range(1, 36))


def test_ra_7394_articles_are_its_sections_and_titles_chapters_its_hierarchy():
    doc = parsed("ra_7394_1992")
    assert doc.title == "THE CONSUMER ACT OF THE PHILIPPINES"
    assert all(u.label.startswith("Article ") for u in doc.sections)
    assert {u.title_path[0].split()[0] for u in doc.sections} == {"TITLE"}


def test_ra_9165_attestation_and_annex_follow_the_last_section():
    doc = parsed("ra_9165_2002")
    kinds = [u.kind for u in doc.units]
    assert kinds[-2:] == ["attestation", "annex"]
    assert doc.sections[-1].text.endswith("national newspapers of general circulation.")
    assert "GLORIA MACAPAGAL-ARROYO" in doc.units[-2].text
    assert doc.units[-1].text.startswith("ANNEX\n") and "4. AMINOREX" in doc.units[-1].text


def test_ra_3720_chapters_head_their_sections():
    doc = parsed("ra_3720_1963")
    assert doc.sections[0].title_path == ("CHAPTER I Title",)
    assert sum(u.kind == "heading" for u in doc.units) == 14


# -- synthetic pages for edge rules -----------------------------------------------------------


def page(body: str, heading: str = "<p>[ REPUBLIC ACT NO. 99, January 2, 2020 ]</p>") -> str:
    return f"<html><body><blockquote>{heading}{body}<a class='id'>The Lawphil Project</a></blockquote></body></html>"


def parse(html: str) -> StatuteDocument:
    return LawphilStatuteParser().parse(html, "https://lawphil.net/statutes/repacts/ra2020/ra_99_2020.html")


@pytest.mark.parametrize(
    "html",
    [
        "<html><body><p>Section 1. x</p></body></html>",  # no content block
        "<html><body><blockquote><p>REPUBLIC ACT NO. 1</p><p>Section 1. x</p></blockquote></body></html>",  # no footer
        page("<p>Section 1. x</p>", heading="<p>EXECUTIVE ORDER NO. 1</p>"),  # not an Act
    ],
)
def test_unknown_layouts_are_refused_not_guessed(html):
    with pytest.raises(StatuteLayoutError) as error:
        parse(html)
    assert error.value.code == "unknown_layout"


def test_glued_section_split_only_for_the_next_number():
    doc = parse(page("<p>Section 5. See the rule. SEC. 9. Not a heading here.</p><p>Section 6. Next. SEC. 7. Glued.</p>"))
    assert [u.label for u in doc.sections] == ["Section 5", "Section 6", "SEC. 7"]
    assert doc.sections[0].text == "Section 5. See the rule. SEC. 9. Not a heading here."


def test_quoted_amendment_keeps_headings_and_out_of_order_sections_inside():
    doc = parse(page(
        '<p>Section 1. Section 5 of RA 1 is amended to read as follows:</p>'
        '<p align="center">"CHAPTER II</p><p align="center">CHAPTER III</p>'
        "<p>Section 5. Quoted, unquoted label, wrong number.</p>"
        '<p>x x x."</p><p>Section 2. Effectivity.</p>'
    ))
    assert [u.label for u in doc.sections] == ["Section 1", "Section 2"]
    assert "CHAPTER III" in doc.sections[0].text and doc.sections[1].title_path == ()


def test_attestation_needs_a_section_before_it():
    doc = parse(page("<p>Approved by the Senate.</p><p>Section 1. x</p><p>Approved: March 3, 2020</p>"))
    assert [u.kind for u in doc.units] == ["caption", "section", "attestation"]
    assert doc.approved_date == date(2020, 1, 2)  # the heading's date wins over the attestation's


def test_unknown_date_stays_unknown():
    doc = parse(page("<p>Section 1. x</p>", heading="<p>REPUBLIC ACT NO. 99</p>"))
    assert doc.approved_date is None and doc.layout == "plain"


def test_malformed_end_tag_is_read_as_a_browser_reads_it():
    """RA 9165's annex has `</B(diethylpropion)<br />`: a browser ends that tag at the <br>'s `>`, swallowing
    "(diethylpropion)" and the break, but not the text after it."""
    doc = parse(page("<p>Section 1. List: 1. <b>A<br />2. B</B(x)<br />\r\n3. <b>C</b></p>"))
    assert doc.sections[0].text == "Section 1. List: 1. A\n2. B 3. C"


def test_only_br_breaks_lines_raw_newlines_are_spaces():
    doc = parse(page("<p>Section 1. One\r\nsentence,<br>new line.</p>"))
    assert doc.sections[0].text == "Section 1. One sentence,\nnew line."


def test_inline_content_outside_paragraphs_stays_one_block():
    doc = parse(page("<p>Section 1. Drugs:</p><dir><font>1. <b>A<br>2. </b>B</font></dir><p>Section 2. x</p>"))
    assert doc.sections[0].text == "Section 1. Drugs:\n1. A\n2. B"


def test_tables_become_tab_separated_rows_inside_their_section():
    doc = parse(page("<p>Section 1. Rates:</p><table><tr><td>Income</td><td>Rate</td></tr><tr><td>Over P1</td><td>5%</td></tr></table>"))
    assert doc.sections[0].text == "Section 1. Rates:\nIncome\tRate\nOver P1\t5%"


def test_only_centered_paragraphs_are_hierarchy_headings():
    doc = parse(page('<p>Section 1. x</p><p>Article II of the Constitution applies.</p><p align="center">CHAPTER 2</p><p>Section 2. y</p>'))
    assert "Article II of the Constitution applies." in doc.sections[0].text
    assert doc.sections[1].title_path == ("CHAPTER 2",)


def test_nothing_after_the_lawphil_footer_is_read():
    html = page("<p>Section 1. x</p>").replace("</blockquote>", "<p>Section 2. Footer trailer, not law.</p></blockquote>")
    assert [u.label for u in parse(html).sections] == ["Section 1"]


def test_section_label_missing_its_period_is_still_a_section():
    # RA 7227 on Lawphil prints "Section 8 Funding Scheme. - ..." with no period after the number.
    doc = parse(page("<p>Section 7. Transfer. - text</p><p>Section 8 Funding Scheme. - The capital ...</p><p>Section 9. Next.</p>"))
    assert [u.label for u in doc.sections] == ["Section 7", "Section 8", "Section 9"]
    assert doc.sections[1].text.startswith("Section 8 Funding Scheme. - The capital")


@pytest.mark.parametrize("paragraph", [
    "Section 8 of this Act shall apply.",          # a reference, not a heading
    "Section 8 Funding Scheme without a dash.",    # no heading-and-dash shape
    "Section 12 Funding Scheme. - out of order",   # not the next number
])
def test_without_a_period_only_a_heading_shaped_next_section_counts(paragraph):
    doc = parse(page(f"<p>Section 7. Transfer. - text</p><p>{paragraph}</p>"))
    assert [u.label for u in doc.sections] == ["Section 7"]
    assert paragraph in doc.sections[0].text
