from app.dto.document_blocks import Block
from app.services.validation import checks


def act_page(*paragraphs: str) -> str:
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return f"<html><body><blockquote>{body}<a class='id'>The Lawphil Project</a></blockquote></body></html>"


def section(label: str, text: str, path: list[str] | None = None) -> Block:
    return Block("section", text, section_label=label, title_path=path or [])


def test_numbering_gap_inside_a_run_warns_for_review_but_does_not_quarantine():
    html = act_page("Section 1. a", "Section 3. b")
    result = checks.act_coverage(html, [section("Section 1", "Section 1. a"), section("Section 3", "Section 3. b")])
    assert (result.outcome, result.severity, result.quarantines) == ("warn", "review", False)
    assert result.evidence["gaps_within_run"] == [[1, 3]]


def test_jump_at_a_new_title_is_not_a_gap():
    html = act_page("Section 100. a", "Section 200. b")
    blocks = [section("Section 100", "Section 100. a", ["TITLE I"]), section("Section 200", "Section 200. b", ["TITLE II"])]
    assert checks.act_coverage(html, blocks).outcome == "pass"


def test_section_the_parser_missed_fails_coverage_with_where():
    html = act_page("Section 1. a", "Section 2. b")
    result = checks.act_coverage(html, [section("Section 1", "Section 1. a\nSection 2. b")])
    assert result.quarantines
    assert (result.evidence["first_difference_at"], result.evidence["independent_near"]) == (1, [2])


def test_sections_quoted_by_an_amending_act_ask_for_review_instead_of_quarantining():
    # RA 12078: Section 2 inserts a new "Section 6" into RA 8178; the paragraph count sees it as a section.
    amending = 'Section 2. New Sections 5 and 6 are inserted:\n"Section 5. Strengthening.\nSection 6. Powers of the DA.'
    html = act_page("Section 1. a", "Section 2. New Sections 5 and 6 are inserted:", "Section 6. Powers of the DA.", "Section 3. b")
    blocks = [section("Section 1", "Section 1. a"), section("Section 2", amending), section("Section 3", "Section 3. b")]
    result = checks.act_coverage(html, blocks)
    assert (result.outcome, result.quarantines) == ("warn", False)
    assert result.evidence == {"sections": 3, "quoted_sections": [[2, 6]]}


def test_extra_number_that_fits_this_acts_own_numbering_still_fails():
    # Section 2 sits between 1 and 3 here: it may be a real section the parser merged into Section 1.
    html = act_page("Section 1. a", "Section 2. b", "Section 3. c")
    blocks = [section("Section 1", "Section 1. a\nSection 2. b"), section("Section 3", "Section 3. c")]
    assert checks.act_coverage(html, blocks).quarantines


def test_extra_number_not_in_the_stored_text_still_fails():
    html = act_page("Section 1. a", "Section 9. quoted", "Section 2. b")
    blocks = [section("Section 1", "Section 1. a"), section("Section 2", "Section 2. b")]  # quoted text lost
    assert checks.act_coverage(html, blocks).quarantines


def test_section_missing_at_the_end_still_fails():
    html = act_page("Section 1. a", "Section 2. b")
    assert checks.act_coverage(html, [section("Section 1", "Section 1. a")]).quarantines


def test_fidelity_ignores_whitespace_but_not_words():
    html = act_page("Section 1. shall not", "apply.")
    assert checks.act_fidelity(html, [section("Section 1", "Section 1.  shall not\napply.")]).outcome == "pass"
    changed = checks.act_fidelity(html, [section("Section 1", "Section 1. shall apply.")])
    assert changed.quarantines and "shallnot" in changed.evidence["source_near"]


def test_decision_without_ruling_or_known_type_only_asks_for_review():
    blocks = [Block("body", "text")]
    for doc_type in ("decision", "unknown"):
        assert checks.decision_structure(blocks, doc_type).outcome == "warn"


def test_footnote_markers_are_matched_within_their_own_opinion():
    blocks = [
        Block("body", "a[^1]"), Block("footnote", "n", section_label="1"),
        Block("opinion", "b[^1]", title_path=["concurring opinion", "X"]),
    ]
    result = checks.decision_structure(blocks, "decision")
    assert result.evidence == {"markers_without_footnote": {"concurring opinion / X": ["1"]}}


def test_missing_metadata_warns():
    assert checks.metadata(None, None).evidence == {"missing": ["title", "issued_date"]}
    assert checks.metadata("t", "2020-01-01").outcome == "pass"


def test_no_legal_text_fails_extraction():
    assert checks.extraction([Block("caption", "REPUBLIC ACT NO. 1")], {"section"}).quarantines
    assert checks.extraction([Block("section", "  ")], {"section"}).quarantines


def test_independent_count_also_reads_a_label_missing_its_period():
    html = act_page("Section 7. a", "Section 8 Funding Scheme. - b", "Section 8 of this Act applies.")
    blocks = [section("Section 7", "Section 7. a"), section("Section 8", "Section 8 Funding Scheme. - b\nSection 8 of this Act applies.")]
    assert checks.act_coverage(html, blocks).outcome == "pass"
