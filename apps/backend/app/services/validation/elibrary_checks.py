"""docs/08 coverage and fidelity for Supreme Court E-Library Act pages (docs/SPEC-elibrary-fallback.md).

The page is read a second way, apart from the E-Library parser: no shared code, patterns or walk. A parser bug then
shows as a disagreement and quarantines the version instead of passing silently. The comparisons themselves are the
same as for Lawphil (`checks.coverage_against`, `checks.fidelity_against`).
"""
import html as html_lib
import re
from collections.abc import Sequence

from selectolax.lexbor import LexborHTMLParser, LexborNode

from app.dto.document_blocks import Block
from app.dto.validation import CheckResult
from app.services.validation.checks import coverage_against, fidelity_against

# Every line break or block boundary ends a line of the page; sections start at a line start or glued after a
# sentence end. Tags are then removed and entities decoded.
_LINE_END = re.compile(r"<br\s*/?>|</?(?:p|div|center|h[1-6]|table|tr|td|th)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
# Label at a line start, as printed by the E-Library, slips included: `SEC. 1.`, `SECTION 1.`, `SEC, 1.`, `SEC 1.`,
# `SEC. 1,` and the Lawphil-style unclosed label followed by a heading and a dash. A line starting with a quote mark
# is quoted amendment text and is not counted.
_LINE_SECTION = re.compile(
    r"^(?:Section|SECTION|SEC[.,]?|Sec\.|Article|ARTICLE)\s*(\d+)(?:-?[A-Z])?"
    r"(?:\s*[.,]|\s+(?=[A-Z][^.]{0,100}\.\s*[-–—]))"
)
# Uppercase only, so a cross-reference in running text ("… under Section 9.") is never counted.
_GLUED_SECTION = re.compile(r"(?<=[.:;\"”] )(?:SECTION|SEC[.,]?)\s*(\d+)\s*[.,](?=\s)")


def act_coverage(html: str, blocks: Sequence[Block]) -> CheckResult:
    return coverage_against(independent_section_numbers(html), blocks)


def act_fidelity(html: str, blocks: Sequence[Block]) -> CheckResult:
    return fidelity_against(independent_act_text(html), blocks)


def independent_section_numbers(html: str) -> list[int]:
    main = _content_block(html)
    if main is None:
        return []
    numbers: list[int] = []
    for line in _LINE_END.split(main.html or ""):
        text = " ".join(html_lib.unescape(_TAG.sub(" ", line)).split())
        if not text or text[0] in "\"“'":
            continue
        own = _LINE_SECTION.match(text)
        if own:
            numbers.append(int(own.group(1)))
        numbers += [int(m.group(1)) for m in _GLUED_SECTION.finditer(text)]
    return numbers


def independent_act_text(html: str) -> str:
    """The content block's text as a browser shows it, minus the printer-friendly link (site navigation)."""
    main = _content_block(html)
    if main is None:
        return ""
    for node in main.css("script, style, a[href*='/showdocsfriendly/']"):
        node.decompose()
    return main.text()


def _content_block(html: str) -> LexborNode | None:
    return LexborHTMLParser(html).css_first("div.single_content")
