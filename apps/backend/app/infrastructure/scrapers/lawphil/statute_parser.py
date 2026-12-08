"""Parses a Lawphil Republic Act page into ordered units (docs/04 "Acts"). New code, not copied from CaseLens.

Page shape (all eras seen, 1963–2024): Lawphil chrome, then one main <blockquote> holding the Act as <p> and
<table> blocks, ending with the footer <a class="id">The Lawphil Project …</a>. Lawphil hides watermarks in
<cite> elements (`1avvphil.ñet`, `ℒαwρhi৷`, …); those and scripts are removed, legal wording never is.

This module only turns the page into text blocks; grouping blocks into caption, heading, section, attestation and
annex units is shared with other sources (`scrapers/statute_units.py`). A page without the expected shape raises
StatuteLayoutError: never guessed.
"""
import re

from selectolax.lexbor import LexborHTMLParser, LexborNode

from app.infrastructure.scrapers.statute_units import (
    LINE_BREAK as _LINE_BREAK,
    LabelPatterns,
    StatuteDocument,
    StatuteLayoutError,
    StatuteUnit,
    build_document,
    clean as _clean,
)

__all__ = ["PARSER_VERSION", "LawphilStatuteParser", "StatuteDocument", "StatuteLayoutError", "StatuteUnit"]

PARSER_VERSION = "lawphil-statute/2"  # /2: a section label missing its period ("Section 8 Funding Scheme. -")

# An own section starts a block: label, number, period. A leading quote mark means quoted (amendment) text.
# The label ends with a period, or (a Lawphil typo, RA 7227 "Section 8 Funding Scheme. - ...") with no period but
# followed by a capitalised heading that ends in a period and a dash; "Section 8 of this Act ..." never matches.
_SECTION = re.compile(
    r"^(Section|SECTION|SEC\.|Sec\.|Article|ARTICLE)\s*(\d+)(-?[A-Z])?(?:\s*(?P<period>\.)|\s+(?=[A-Z][^.]{0,100}\.\s*[-\u2013\u2014]))"
)
# Lawphil sometimes drops the <p> before a section: "…reasonable. SEC. 1145. Disposition …" (RA 10863).
_INLINE_SECTION = re.compile(r"(?<=[.:;\"”] )SEC\.\s*(\d+)\s*\.")
_PATTERNS = LabelPatterns(start=_SECTION, inline=_INLINE_SECTION)


class LawphilStatuteParser:
    def parse(self, html: str, url: str) -> StatuteDocument:
        main = LexborHTMLParser(html).css_first("blockquote")
        if main is None or main.css_first("a.id") is None:
            raise StatuteLayoutError(f"{url}: no Lawphil content block with footer")
        for node in main.css("cite, script, style"):
            node.decompose()
        # In the DOM, not the raw HTML: a malformed tag such as `</B(x)<br />` must end where browsers end it.
        for node in main.css("br"):
            node.replace_with(_LINE_BREAK)
        return build_document(_blocks(main), _PATTERNS, url)


_BLOCK_TAGS = frozenset(
    {"p", "div", "dir", "blockquote", "center", "ul", "ol", "li", "dl", "dt", "dd", "pre", "hr",
     "h1", "h2", "h3", "h4", "h5", "h6"}
)


def _blocks(main: LexborNode) -> list[tuple[str, bool]]:
    """(text, centered) per block in document order: each leaf <p>, each whole <table>, and each run of inline
    content outside a <p> (e.g. `<dir><font>1. <b>A</b>`). Stops at the Lawphil footer."""
    out: list[tuple[str, bool]] = []
    run: list[str] = []

    def flush() -> None:
        text = _clean("".join(run))
        run.clear()
        if text:
            out.append((text, False))

    def walk(node: LexborNode) -> bool:
        """Returns True once the footer is reached."""
        for child in node.iter(include_text=True):
            tag = child.tag
            if tag == "-text":
                run.append(child.text(deep=False))
            elif tag == "a" and "id" in (child.attributes.get("class") or "").split():
                flush()
                return True
            elif tag == "table":
                flush()
                rows = ["\t".join(" ".join(_clean(c.text()).split()) for c in tr.css("td, th")) for tr in child.css("tr")]
                text = "\n".join(r for r in rows if r.strip())
                if text:
                    out.append((text, False))
            elif tag == "p" and not _has_descendant(child, "p, table, a.id"):
                flush()
                text = _clean(child.text())
                if text:
                    out.append((text, (child.attributes.get("align") or "").lower() == "center"))
            elif tag not in _BLOCK_TAGS and not _has_descendant(child, "p, table, a.id"):
                run.append(child.text())  # inline element: part of the surrounding run
            else:
                if tag in _BLOCK_TAGS:
                    flush()
                if walk(child):
                    return True
                if tag in _BLOCK_TAGS:
                    flush()
        return False

    walk(main)
    flush()
    return out


def _has_descendant(node: LexborNode, selector: str) -> bool:
    # selectolax's node.css() also matches the node itself
    return any(match.mem_id != node.mem_id for match in node.css(selector))
