"""Parse one fetched page for its document type and run the docs/08 checks that need the parse. A page the parser
cannot read is not an error here: it yields no blocks and a failed `layout` check, so the version is quarantined
with its evidence instead of being guessed (docs/04)."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from app.dto.document_blocks import Block
from app.dto.validation import CheckResult
from app.infrastructure.scrapers.elibrary.statute_parser import PARSER_VERSION as ELIBRARY_STATUTE_PARSER_VERSION
from app.infrastructure.scrapers.lawphil.domain.errors import CaseParseError
from app.infrastructure.scrapers.lawphil.domain.value_objects import GrNumber
from app.infrastructure.scrapers.lawphil.html_parser import PARSER_VERSION as CASE_PARSER_VERSION
from app.infrastructure.scrapers.lawphil.ports import CaseParser
from app.infrastructure.scrapers.lawphil.statute_parser import (
    PARSER_VERSION as STATUTE_PARSER_VERSION,
    LawphilStatuteParser,
    StatuteDocument,
    StatuteLayoutError,
)
from app.services.collection.decision_blocks import decision_blocks
from app.services.validation import checks, elibrary_checks

DECISION_PARSER_VERSION = f"lawphil-decision/{CASE_PARSER_VERSION}"
_AFTER_LAYOUT_FAILURE = ("identity", "extraction", "structure", "coverage", "fidelity", "metadata")


class StatuteParser(Protocol):
    def parse(self, html: str, url: str) -> StatuteDocument: ...


@dataclass(frozen=True)
class _StatuteChecks:
    """What differs between sources for the same Act layout: the parser version and the independent readers."""

    parser_version: str
    coverage: Callable[[str, list[Block]], CheckResult]
    fidelity: Callable[[str, list[Block]], CheckResult]


_STATUTE_CHECKS = {
    "lawphil": _StatuteChecks(STATUTE_PARSER_VERSION, checks.act_coverage, checks.act_fidelity),
    "elibrary": _StatuteChecks(ELIBRARY_STATUTE_PARSER_VERSION, elibrary_checks.act_coverage, elibrary_checks.act_fidelity),
}


@dataclass(frozen=True)
class Extraction:
    parser_version: str
    blocks: list[Block]
    title: str | None
    issued_date: date | None
    checks: list[CheckResult]


def extract_decision(html: str, url: str, identifier: str, parser: CaseParser) -> Extraction:
    try:
        case = parser.parse(html, url)
    except CaseParseError as exc:
        return _unreadable(DECISION_PARSER_VERSION, str(exc))
    blocks = decision_blocks(case)
    expected = GrNumber(identifier.removeprefix("G.R. No. ")).value
    return Extraction(DECISION_PARSER_VERSION, blocks, case.title, case.decision_date, [
        checks.passed("layout", parser=DECISION_PARSER_VERSION),
        checks.identity(expected, [GrNumber(n).value for n in case.all_numbers]),
        checks.extraction(blocks, {"body", "ruling"}),
        checks.decision_structure(blocks, case.doc_type.value),
        checks.not_checked("coverage", "no independent paragraph count for decisions yet"),
        checks.not_checked("fidelity", "the copied decision parser normalizes typography; no independent comparison yet"),
        checks.metadata(case.title, case.decision_date),
    ])


def extract_statute(
    html: str, url: str, identifier: str, parser: StatuteParser | LawphilStatuteParser, source_key: str = "lawphil"
) -> Extraction:
    """`source_key` picks the parser version and the coverage/fidelity readers of the page's own site."""
    per_source = _STATUTE_CHECKS[source_key]
    try:
        document = parser.parse(html, url)
    except StatuteLayoutError as exc:
        return _unreadable(per_source.parser_version, str(exc))
    blocks = statute_blocks(document)
    return Extraction(per_source.parser_version, blocks, document.title, document.approved_date, [
        checks.passed("layout", parser=per_source.parser_version, layout=document.layout),
        checks.identity(identifier.removeprefix("RA "), [document.act_number]),
        checks.extraction(blocks, {"section"}),
        per_source.coverage(html, blocks),
        per_source.fidelity(html, blocks),
        checks.metadata(document.title, document.approved_date),
    ])


def statute_blocks(document: StatuteDocument) -> list[Block]:
    return [
        Block(unit.kind, unit.text, section_label=unit.label, title_path=list(unit.title_path), locator={"source": unit.locator})
        for unit in document.units
    ]


def _unreadable(parser_version: str, reason: str) -> Extraction:
    return Extraction(parser_version, [], None, None, [
        checks.failed("layout", reason=reason),
        *(checks.not_checked(key, "page layout not recognized") for key in _AFTER_LAYOUT_FAILURE),
    ])
