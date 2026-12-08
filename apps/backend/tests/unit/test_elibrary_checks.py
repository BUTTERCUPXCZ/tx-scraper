"""Coverage and fidelity for E-Library Act pages: readers independent of the E-Library parser, compared with its
output (docs/08, docs/SPEC-elibrary-fallback.md)."""
import dataclasses
from functools import cache
from pathlib import Path

from app.dto.document_blocks import Block
from app.infrastructure.scrapers.elibrary.statute_parser import ElibraryStatuteParser
from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.services.collection.extraction import statute_blocks
from app.services.validation import checks, elibrary_checks

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
URL = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"


@cache
def ra_10863_html() -> str:
    return (FIXTURES / "elibrary_statutes" / "ra_10863_2016.html").read_bytes().decode("utf-8")


def ra_10863_blocks() -> list[Block]:
    return statute_blocks(ElibraryStatuteParser().parse(ra_10863_html(), URL))


def page(body: str) -> str:
    return (
        "<html><body><div class='single_content'><div align='right'>"
        "<a href='https://elibrary.judiciary.gov.ph/thebookshelf/showdocsfriendly/2/1'>View printer friendly version</a>"
        f"</div><center><h2>[ REPUBLIC ACT NO. 99, January 2, 2020 ]</h2></center><div align='JUSTIFY'>{body}</div>"
        "</div><div id='credits'>Supreme Court E-Library</div></body></html>"
    )


def section(label: str, text: str) -> Block:
    return Block("section", text, section_label=label)


# -- the saved page ---------------------------------------------------------------------------


def test_ra_10863_passes_coverage_and_fidelity():
    blocks = ra_10863_blocks()
    coverage = elibrary_checks.act_coverage(ra_10863_html(), blocks)
    fidelity = elibrary_checks.act_fidelity(ra_10863_html(), blocks)
    assert (coverage.outcome, coverage.evidence) == ("pass", {"sections": 315})
    assert fidelity.outcome == "pass"


def test_independent_count_matches_the_lawphil_page_of_the_same_act():
    lawphil = decode_html((FIXTURES / "lawphil_statutes" / "ra_10863_2016.html").read_bytes(), "text/html")
    assert elibrary_checks.independent_section_numbers(ra_10863_html()) == checks.independent_section_numbers(lawphil)


def test_a_section_the_parser_lost_fails_coverage():
    blocks = [b for b in ra_10863_blocks() if b.section_label != "SEC. 1145"]
    result = elibrary_checks.act_coverage(ra_10863_html(), blocks)
    assert result.quarantines
    assert result.evidence["parsed"] == 314 and result.evidence["independent"] == 315


def test_one_changed_digit_fails_fidelity():
    blocks = ra_10863_blocks()
    index = next(i for i, b in enumerate(blocks) if b.section_label == "SEC 1802")
    blocks[index] = dataclasses.replace(blocks[index], content=blocks[index].content.replace("1802", "1803", 1))
    result = elibrary_checks.act_fidelity(ra_10863_html(), blocks)
    assert result.quarantines and "1803" in result.evidence["stored_near"]


def test_a_parser_with_lawphil_label_rules_is_caught(monkeypatch):
    """Lawphil's labels have no `SEC,`/`SEC ` forms: such a parser folds SEC, 1105 and SEC 1802 into the section
    before. Coverage must disagree; the text is all there, so fidelity alone would not notice."""
    from app.infrastructure.scrapers.elibrary import statute_parser as elibrary
    from app.infrastructure.scrapers.lawphil import statute_parser as lawphil

    monkeypatch.setattr(elibrary, "_PATTERNS", dataclasses.replace(elibrary._PATTERNS, start=lawphil._SECTION))
    blocks = statute_blocks(elibrary.ElibraryStatuteParser().parse(ra_10863_html(), URL))
    assert elibrary_checks.act_coverage(ra_10863_html(), blocks).quarantines
    assert elibrary_checks.act_fidelity(ra_10863_html(), blocks).outcome == "pass"


def test_a_parser_that_drops_the_attestation_is_caught():
    blocks = [b for b in ra_10863_blocks() if b.block_type != "attestation"]
    assert elibrary_checks.act_fidelity(ra_10863_html(), blocks).quarantines


# -- edge rules -------------------------------------------------------------------------------


def test_misprinted_and_glued_labels_are_counted():
    html = page("SEC. 1. a.<br><br>SEC, 2. b. SEC. 3. c.<br><br>SEC 4. d.<br><br>SEC. 5, Heading. – e.")
    assert elibrary_checks.independent_section_numbers(html) == [1, 2, 3, 4, 5]


def test_quoted_sections_and_cross_references_are_not_counted():
    html = page('SEC. 1. Section 9 of RA 1 is amended to read:<br><br>"SEC. 9. Quoted."<br><br>SEC. 2. See Section 9.')
    assert elibrary_checks.independent_section_numbers(html) == [1, 2]


def test_fidelity_ignores_whitespace_and_the_printer_link_only():
    html = page("SEC. 1. shall not<br>apply.")
    assert elibrary_checks.act_fidelity(html, [section("SEC. 1", "SEC. 1. shall not\napply.")]).quarantines  # caption missing
    stored = [Block("caption", "[ REPUBLIC ACT NO. 99, January 2, 2020 ]"), section("SEC. 1", "SEC. 1.  shall not\napply.")]
    assert elibrary_checks.act_fidelity(html, stored).outcome == "pass"
    stored[1] = section("SEC. 1", "SEC. 1. shall apply.")
    assert elibrary_checks.act_fidelity(html, stored).quarantines


def test_a_page_without_the_content_block_fails_both_checks():
    html = "<html><body><p>SEC. 1. a.</p></body></html>"
    blocks = [section("SEC. 1", "SEC. 1. a.")]
    assert elibrary_checks.act_coverage(html, blocks).quarantines
    assert elibrary_checks.act_fidelity(html, blocks).quarantines
