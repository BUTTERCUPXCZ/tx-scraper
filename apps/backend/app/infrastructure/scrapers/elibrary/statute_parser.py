"""Parses a Supreme Court E-Library Republic Act page (`/thebookshelf/showdocs/2/<id>`) into ordered units, the same
unit kinds as the Lawphil parser (docs/SPEC-elibrary-fallback.md). New code.

Page shape (RA 10863, tests/fixtures/elibrary_statutes/EXPECTED.md): site chrome, then `div.single_content` holding a
"View printer friendly version" link, a citation line, the caption in `<H2>`, the title in `<H3>`, and one
`<div align="JUSTIFY">` with the whole Act. Pieces are separated by `<br><br>`, not `<p>`; TITLE/CHAPTER headings sit in
`<center>`, often several in one; signatures are `<table>`s. Only the printer link is dropped; every other character
of the content block is kept as printed.

This module only turns the page into text blocks; `scrapers/statute_units.py` groups them into units. A page
without the content block or the `REPUBLIC ACT NO. N` caption raises StatuteLayoutError: never guessed.
"""
import re

from selectolax.lexbor import LexborHTMLParser, LexborNode

from app.infrastructure.scrapers.statute_units import (
    LEVELS,
    LINE_BREAK,
    LabelPatterns,
    StatuteDocument,
    StatuteLayoutError,
    StatuteUnit,
    build_document,
    clean,
)

__all__ = ["PARSER_VERSION", "ElibraryStatuteParser", "StatuteDocument", "StatuteLayoutError", "StatuteUnit"]

PARSER_VERSION = "elibrary-statute/1"

# Labels as the E-Library prints them, slips included (RA 10863): `SEC. 101.`, `SECTION 100.`, `SEC, 1105.`,
# `SEC 1802.`, and `SEC. 701,` with a comma after the number. A label closed by a comma is not a `period` close, so it
# only opens the next expected section: "SEC. 5, as amended, …" in running text stays text.
_SECTION = re.compile(
    r"^(Section|SECTION|SEC[.,]?|Sec\.|Article|ARTICLE)\s*(\d+)(-?[A-Z])?"
    r"(?:\s*(?P<period>\.)|(?=\s*,)|\s+(?=[A-Z][^.]{0,100}\.\s*[-–—]))"
)
# A label glued to the end of the previous piece: "…the consignees. SEC. 405. Liability …" (RA 10863).
_INLINE_SECTION = re.compile(r"(?<=[.:;\"”] )(?:SECTION|SEC[.,]?)\s*(\d+)\s*[.,]")
# Headings as printed, including `CHAPTER4` with no space (RA 10863; Lawphil prints `CHAPTER 4`). A missing space is
# accepted only before a number, so words such as PARTIES or TITLED never open a level.
_HEADING = re.compile(rf"^({'|'.join(LEVELS)})(?:\s+([IVXLCDM]+|\d+|[A-Z]+)\b|(\d+)\b)", re.I)
_PATTERNS = LabelPatterns(start=_SECTION, inline=_INLINE_SECTION, heading=_HEADING)

_PIECE_BREAK = re.compile(rf"(?:{LINE_BREAK}[\s ]*){{2,}}")  # a blank line: <br><br>
_BLOCK_TAGS = frozenset(
    {"p", "div", "dir", "blockquote", "center", "ul", "ol", "li", "dl", "dt", "dd", "pre", "hr",
     "h1", "h2", "h3", "h4", "h5", "h6"}
)
_CENTERING_TAGS = frozenset({"center", "h1", "h2", "h3", "h4", "h5", "h6"})


class ElibraryStatuteParser:
    def parse(self, html: str, url: str) -> StatuteDocument:
        main = LexborHTMLParser(html).css_first("div.single_content")
        if main is None:
            raise StatuteLayoutError(f"{url}: no E-Library content block (div.single_content)")
        for node in main.css("script, style"):
            node.decompose()
        for link in main.css("a"):
            if (link.text() or "").strip() == "View printer friendly version":
                (link.parent if link.parent is not None and link.parent.tag == "div" else link).decompose()
        # In the DOM, not the raw HTML, so malformed markup ends where a browser ends it.
        for node in main.css("br"):
            node.replace_with(LINE_BREAK)
        return build_document(_blocks(main), _PATTERNS, url)


def _blocks(main: LexborNode) -> list[tuple[str, bool]]:
    """(text, centered) per block in document order: each piece between blank lines, each whole <table>, and inside
    a centered element one block per heading (a TITLE line with the lines under it, then the CHAPTER line …)."""
    out: list[tuple[str, bool]] = []
    run: list[str] = []

    def flush(centered: bool) -> None:
        pieces = [text for text in (clean(p) for p in _PIECE_BREAK.split("".join(run))) if text]
        run.clear()
        if not centered:
            out.extend((text, False) for text in pieces)
            return
        group: list[str] = []
        for text in pieces:
            if group and _HEADING.match(text):
                out.append(("\n".join(group), True))
                group = []
            group.append(text)
        if group:
            out.append(("\n".join(group), True))

    def walk(node: LexborNode, centered: bool) -> None:
        for child in node.iter(include_text=True):
            tag = child.tag
            if tag == "-text":
                run.append(child.text(deep=False))
            elif tag.startswith("_") or tag.startswith("!"):
                continue  # comments and doctype nodes carry no page text
            elif tag == "table":
                flush(centered)
                rows = ["\t".join(" ".join(clean(c.text()).split()) for c in tr.css("td, th")) for tr in child.css("tr")]
                text = "\n".join(r for r in rows if r.strip())
                if text:
                    out.append((text, False))
            elif tag in _BLOCK_TAGS:
                inner = centered or tag in _CENTERING_TAGS or (child.attributes.get("align") or "").lower() == "center"
                flush(centered)
                walk(child, inner)
                flush(inner)
            else:
                walk(child, centered)  # inline element (<i>, <b>, <font>): part of the surrounding piece

    walk(main, False)
    flush(False)
    return out
