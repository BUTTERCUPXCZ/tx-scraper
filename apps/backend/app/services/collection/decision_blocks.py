"""Map a parsed Lawphil decision (copied CaseLens `Case`) to ordered blocks (docs/06 document_sections).

Every block's content is text the parser read from the page; nothing is composed or rewritten, except that
the copied parser writes each in-text footnote reference as `[^N]` (N = the footnote's number, whose text is
the matching footnote block). Fidelity checks must treat `[^N]` as that marker, not as source text (docs/08).
One block per source paragraph, then footnotes, then each separate opinion with its own footnotes:
the order the page prints them.
"""
from app.dto.document_blocks import Block
from app.infrastructure.scrapers.lawphil.domain.entities import Case, Footnote
from app.infrastructure.scrapers.lawphil.domain.services.ruling_locator import RulingLocator
# The copied parser's own caption patterns, so caption detection agrees with how it read the header.
from app.infrastructure.scrapers.lawphil.html_parser import _AUTHOR, _SPACED_TITLE

_CAPTION_SEARCH_LIMIT = 30  # the caption is at the top; never scan into the body


def decision_blocks(case: Case) -> list[Block]:
    paragraphs = case.full_text.split("\n")
    caption_end = _caption_end(paragraphs)
    ruling = RulingLocator().locate(paragraphs)

    blocks: list[Block] = []
    for index, text in enumerate(paragraphs):
        if index <= caption_end:
            kind = "caption"
        elif ruling is not None and ruling.first <= index <= ruling.last:
            kind = "ruling"
        else:
            kind = "body"
        blocks.append(Block(kind, text, locator={"part": "decision", "paragraph": index}))
    blocks += _footnotes(case.footnotes, title_path=[])

    for number, opinion in enumerate(case.opinions):
        title_path = [f"{opinion.kind} opinion", opinion.author or "unknown author"]
        for index, text in enumerate(opinion.text.split("\n")):
            blocks.append(Block("opinion", text, title_path=title_path, locator={"part": "opinion", "opinion": number, "paragraph": index}))
        blocks += _footnotes(opinion.footnotes, title_path=title_path)
    return blocks


def _caption_end(paragraphs: list[str]) -> int:
    """Index of the last caption paragraph (the ponente line, else the DECISION/RESOLUTION title); -1 if none."""
    top = paragraphs[:_CAPTION_SEARCH_LIMIT]
    for pattern in (_AUTHOR, _SPACED_TITLE):
        found = [i for i, text in enumerate(top) if pattern.match(text.strip())]
        if found:
            return found[0]
    return -1


def _footnotes(footnotes: list[Footnote], title_path: list[str]) -> list[Block]:
    return [
        Block("footnote", note.text, section_label=str(note.number), title_path=title_path, locator={"anchor": note.anchor})
        for note in footnotes
    ]
