"""docs/08 checks. The Act coverage and fidelity checks read the page a second way, without the statute parser's
walk or rules, so a parser bug shows as a disagreement instead of passing silently."""
import html as html_lib
import re
from collections.abc import Sequence

from selectolax.lexbor import LexborHTMLParser

from app.dto.document_blocks import Block
from app.dto.validation import CheckResult

VALIDATOR_VERSION = "tx-validate/3"  # /2: quoted sections of amending Acts; /3: section label missing its period

_FOOTER = re.compile(r"<a\s+class=\"?id\"?", re.I)
_PARAGRAPH = re.compile(r"<p(?=[\s>])", re.I)  # lookahead: keep the ">" of a bare <p> for the split below
_TAG = re.compile(r"<[^>]+>")
_OWN_SECTION = re.compile(
    r"^(?:Section|SECTION|SEC\.|Sec\.|Article|ARTICLE)\s*(\d+)(?:-?[A-Z])?(?:\s*\.|\s+(?=[A-Z][^.]{0,100}\.\s*[-\u2013\u2014]))"
)
_GLUED_SECTION = re.compile(r"(?<=[.:;\"”] )SEC\.\s*(\d+)\s*\.")
_MARKER = re.compile(r"\[\^(\d+)\]")


def passed(key: str, **evidence) -> CheckResult:
    return CheckResult(key, "pass", evidence=evidence)


def failed(key: str, severity: str = "quarantine", **evidence) -> CheckResult:
    return CheckResult(key, "fail", severity, evidence)


def warned(key: str, **evidence) -> CheckResult:
    return CheckResult(key, "warn", "review", evidence)


def not_checked(key: str, reason: str) -> CheckResult:
    return CheckResult(key, "not_checked", "review", {"reason": reason})


def identity(expected: str, observed: Sequence[str]) -> CheckResult:
    evidence = {"expected": expected, "observed": sorted(observed)}
    return passed("identity", **evidence) if expected in observed else failed("identity", **evidence)


def extraction(blocks: Sequence[Block], content_types: set[str]) -> CheckResult:
    """Nonempty legal text in at least one block of the main kind (Act: section; decision: body or ruling)."""
    found = sum(1 for b in blocks if b.block_type in content_types and b.content.strip())
    return passed("extraction", blocks=found) if found else failed("extraction", blocks=0, expected=sorted(content_types))


def metadata(title: str | None, issued: object | None) -> CheckResult:
    missing = [name for name, value in (("title", title), ("issued_date", issued)) if value is None]
    return warned("metadata", missing=missing) if missing else passed("metadata")


def integrity(expected_sha256: str, stored_sha256: str) -> CheckResult:
    evidence = {"expected": expected_sha256, "stored": stored_sha256}
    return passed("integrity", **evidence) if expected_sha256 == stored_sha256 else failed("integrity", **evidence)


# -- Acts -------------------------------------------------------------------------------------


def act_coverage(html: str, blocks: Sequence[Block]) -> CheckResult:
    """Lawphil page: section numbers counted from the plain text of each <p> (labels at paragraph start, plus
    `SEC. N.` glued mid-paragraph) must equal the parser's sections, in order."""
    return coverage_against(independent_section_numbers(html), blocks)


def coverage_against(independent: list[int], blocks: Sequence[Block]) -> CheckResult:
    """Section numbers read independently from the page must equal the parser's sections, in order (quoted sections
    of an amending Act excepted, see _quoted_sections). Numbering gaps inside a hierarchy run only warn."""
    parsed = [(_number(b.section_label), tuple(b.title_path[:1])) for b in blocks if b.block_type == "section"]
    numbers = [n for n, _ in parsed]
    if numbers != independent and (quoted := _quoted_sections(blocks, numbers, independent)) is not None:
        return warned("coverage", sections=len(numbers), quoted_sections=quoted)
    if numbers != independent:
        at = next((i for i, (a, b) in enumerate(zip(numbers, independent)) if a != b), min(len(numbers), len(independent)))
        return failed(
            "coverage", parsed=len(numbers), independent=len(independent), first_difference_at=at,
            parsed_near=numbers[at:at + 3], independent_near=independent[at:at + 3],
        )
    gaps = [
        [previous[0], current[0]]
        for previous, current in zip(parsed, parsed[1:])
        if current[0] > previous[0] + 1 and current[1] == previous[1]
    ]
    if gaps:
        return warned("coverage", sections=len(numbers), gaps_within_run=gaps)
    return passed("coverage", sections=len(numbers))


def _quoted_sections(blocks: Sequence[Block], numbers: list[int], independent: list[int]) -> list[list[int]] | None:
    """An amending Act quotes the sections it inserts or rewrites ("Section 6. Powers of the DA ..."), and the
    paragraph count sees those as sections. Explains the difference as such only when every parsed section is found
    in order, and every extra number is outside the parser's numbering at that point (so it cannot be a missed section
    of this Act) and appears in the stored text of the section it follows. Returns [[that section, quoted number]],
    or None when anything else differs: then the check still fails."""
    sections = [b for b in blocks if b.block_type == "section"]
    found, quoted = 0, []
    for n in independent:
        if found < len(numbers) and n == numbers[found]:
            found += 1
            continue
        if found == 0:
            return None
        previous, following = numbers[found - 1], numbers[found] if found < len(numbers) else None
        if n > previous and (following is None or n < following):
            return None  # could be a section of this Act the parser missed
        if not re.search(rf"(?:Section|SECTION|SEC\.|Sec\.|Article|ARTICLE)\s*{n}(?:-?[A-Z])?\s*\.", sections[found - 1].content):
            return None
        quoted.append([previous, n])
    return quoted if found == len(numbers) else None


def act_fidelity(html: str, blocks: Sequence[Block]) -> CheckResult:
    """Lawphil page: the text as a browser shows it (main block, minus <cite> watermarks, scripts and the footer)."""
    return fidelity_against(independent_act_text(html), blocks)


def fidelity_against(source_text: str, blocks: Sequence[Block]) -> CheckResult:
    """The page's own text equals the stored text; only whitespace is normalized (docs/08), so every number and
    negation is compared."""
    source = _squash(source_text)
    stored = _squash("".join(b.content for b in blocks))
    if source == stored:
        return passed("fidelity", characters=len(stored))
    at = next((i for i, (a, b) in enumerate(zip(source, stored)) if a != b), min(len(source), len(stored)))
    return failed(
        "fidelity", source_characters=len(source), stored_characters=len(stored), first_difference_at=at,
        source_near=source[max(0, at - 40):at + 40], stored_near=stored[max(0, at - 40):at + 40],
    )


def independent_section_numbers(html: str) -> list[int]:
    start = html.find("<blockquote")
    footer = _FOOTER.search(html, max(start, 0))
    body = html[max(start, 0):footer.start() if footer else len(html)]
    numbers: list[int] = []
    for chunk in _PARAGRAPH.split(body)[1:]:
        text = " ".join(html_lib.unescape(_TAG.sub(" ", chunk.split(">", 1)[-1])).split())
        own = _OWN_SECTION.match(text)
        if own:
            numbers.append(int(own.group(1)))
        numbers += [int(m.group(1)) for m in _GLUED_SECTION.finditer(text)]
    return numbers


def independent_act_text(html: str) -> str:
    main = LexborHTMLParser(html).css_first("blockquote")
    if main is None:
        return ""
    for node in main.css("cite, script, style"):
        node.decompose()
    text = main.text()
    footer = text.find("The Lawphil Project")
    return text if footer < 0 else text[:footer]


# -- decisions --------------------------------------------------------------------------------


def decision_structure(blocks: Sequence[Block], doc_type: str) -> CheckResult:
    """Every `[^N]` marker has footnote N in the same part (decision, or that opinion); a ruling was found."""
    markers: dict[tuple, set[str]] = {}
    notes: dict[tuple, set[str]] = {}
    for b in blocks:
        part = tuple(b.title_path)
        if b.block_type == "footnote":
            notes.setdefault(part, set()).add(b.section_label)
        else:
            markers.setdefault(part, set()).update(_MARKER.findall(b.content))
    orphans = {" / ".join(part) or "decision": sorted(m - notes.get(part, set()), key=int) for part, m in markers.items()}
    orphans = {part: numbers for part, numbers in orphans.items() if numbers}
    if orphans:
        return failed("decision_structure", markers_without_footnote=orphans)
    ruling = any(b.block_type == "ruling" for b in blocks)
    if not ruling or doc_type not in ("decision", "resolution"):
        return warned("decision_structure", ruling_found=ruling, doc_type=doc_type)
    return passed("decision_structure", doc_type=doc_type)


def _number(label: str | None) -> int:
    return int(re.search(r"\d+", label or "0").group())


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)
