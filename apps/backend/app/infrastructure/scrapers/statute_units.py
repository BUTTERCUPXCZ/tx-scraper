"""Site-independent half of Act parsing: ordered text blocks in, ordered units out (docs/04 "Acts").

Each source's parser turns its page into `(text, centered)` blocks, where `\\n` inside a text marks a printed line
break. This module groups those blocks into units, in page order: caption (heading, title, enacting clause), heading
(BOOK/PART/TITLE/CHAPTER/ARTICLE I), section, attestation (from `Approved` after the last section: signatories,
legislative history) and annex (after an `ANNEX` marker). Text quoted after "to read as follows" stays inside the
amending section. A page without a `REPUBLIC ACT NO. N` caption raises StatuteLayoutError: never guessed.

The source decides what an own section label and a heading look like (`LabelPatterns`), because sites print slips
differently.
Extracted unchanged from the Lawphil parser (lawphil-statute/2) when the E-Library parser was added.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime

SPACES = re.compile(r"[\s ]+")
LINE_BREAK = "\x1e"  # stands for <br> until text is cleaned; raw newlines in HTML are only spaces
_ACT_HEADING = re.compile(r"\bREPUBLIC\s+ACT\s+NO\.?\s*(\d+)", re.I)
_DATE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})"
)
LEVELS = ("BOOK", "PART", "TITLE", "SUBTITLE", "CHAPTER", "ARTICLE")
HEADING = re.compile(rf"^({'|'.join(LEVELS)})\s+([IVXLCDM]+|\d+|[A-Z]+)\b", re.I)
_QUOTE_OPENS = re.compile(r"\bto\s+read\s+as\s+follows\b", re.I)
_ATTESTATION = re.compile(r"^Approved\b")
_ANNEX = re.compile(r"^(ANNEX|APPENDIX|SCHEDULE)(\s+[A-Z0-9]+)?$")


class StatuteLayoutError(Exception):
    """The page does not match a known Act layout for its source; collection must quarantine, not guess."""

    code = "unknown_layout"


@dataclass(frozen=True)
class StatuteUnit:
    kind: str  # caption | heading | section | attestation | annex
    text: str
    label: str | None = None  # as printed, e.g. "Section 100", "SEC. 1145", "Article 7"
    number: int | None = None
    title_path: tuple[str, ...] = ()
    locator: str = ""  # "block:<index>" of the first source block in walk order


@dataclass(frozen=True)
class StatuteDocument:
    act_number: str
    title: str | None
    approved_date: date | None
    layout: str  # "bracketed" ([ REPUBLIC ACT NO. N, date ]) or "plain" (REPUBLIC ACT No. N  date)
    units: tuple[StatuteUnit, ...]

    @property
    def sections(self) -> list[StatuteUnit]:
        return [u for u in self.units if u.kind == "section"]


@dataclass(frozen=True)
class LabelPatterns:
    """How one source prints an own section label and a hierarchy heading.

    `start` matches at the start of a block. Groups: 1 = label word as printed, 2 = number, 3 = optional letter
    suffix; the named group `period` is set when the label is properly closed. Without it, the label only counts for
    the next expected number, so "Section 8 of this Act …" in running text never opens a section.
    `inline` finds a label glued mid-block after a sentence end; group 1 = number.
    `heading` matches a centered block that opens a level; group 1 = the level word (one of LEVELS).
    """

    start: re.Pattern[str]
    inline: re.Pattern[str]
    heading: re.Pattern[str] = HEADING


@dataclass
class _Builder:
    units: list[StatuteUnit] = field(default_factory=list)
    kind: str = "caption"
    lines: list[str] = field(default_factory=list)
    label: str | None = None
    number: int | None = None
    path: list[tuple[int, str]] = field(default_factory=list)  # (level index, heading text)
    locator: str = "block:0"
    quoting: bool = False
    last_section: int | None = None

    def flush(self) -> None:
        if self.lines:
            self.units.append(
                StatuteUnit(self.kind, "\n".join(self.lines), self.label, self.number, self.title_path(), self.locator)
            )
        self.lines = []

    def start(self, kind: str, locator: str, label: str | None = None, number: int | None = None) -> None:
        self.flush()
        self.kind, self.locator, self.label, self.number, self.quoting = kind, locator, label, number, False
        if kind == "section":
            self.last_section = number

    def title_path(self) -> tuple[str, ...]:
        return tuple(text for _, text in self.path)


def build_document(blocks: list[tuple[str, bool]], patterns: LabelPatterns, url: str) -> StatuteDocument:
    units = build_units(blocks, patterns)
    caption = " ".join(u.text for u in units if u.kind == "caption")
    heading = _ACT_HEADING.search(caption)
    if heading is None:
        raise StatuteLayoutError(f"{url}: no 'REPUBLIC ACT NO. N' heading before the first section")
    return StatuteDocument(
        act_number=heading.group(1),
        title=_title(caption[heading.end():]),
        approved_date=_approved_date(caption[heading.start():], units),
        layout="bracketed" if re.search(r"\[\s*REPUBLIC\s+ACT", caption, re.I) else "plain",
        units=tuple(units),
    )


def build_units(blocks: list[tuple[str, bool]], patterns: LabelPatterns) -> list[StatuteUnit]:
    b = _Builder()
    for index, (text, centered) in enumerate(blocks):
        locator = f"block:{index}"
        section = patterns.start.match(text)
        last = b.last_section
        if b.kind == "annex" or (b.kind == "attestation" and not _ANNEX.match(text)):
            b.lines.append(text)
        elif b.kind == "attestation":
            b.start("annex", locator)
            b.lines.append(text)
        elif section and (not b.quoting or int(section.group(2)) == (last or 0) + 1) and (
            section.group("period") or int(section.group(2)) == (last or 0) + 1  # unclosed label: only the next number
        ):
            b.start("section", locator, _label(section), int(section.group(2)))
            _section_text(b, text, index, patterns)
        elif b.quoting:
            b.lines.append(text)
        elif last is not None and _ATTESTATION.match(text):
            b.start("attestation", locator)
            b.lines.append(text)
        elif centered and (heading := patterns.heading.match(text)) and len(text) <= 300:
            level = LEVELS.index(heading.group(1).upper())
            b.start("heading", locator)
            b.path = [(lv, t) for lv, t in b.path if lv < level] + [(level, " ".join(text.split()))]
            b.lines.append(text)
        elif b.kind == "section":
            _section_text(b, text, index, patterns)
        else:
            b.lines.append(text)  # caption, or text under a heading before its first section
    b.flush()
    return b.units


def _section_text(b: _Builder, text: str, index: int, patterns: LabelPatterns) -> None:
    """Append text to the current section, splitting off a section the source glued into the paragraph."""
    while not b.quoting:
        inline = next(
            (m for m in patterns.inline.finditer(text) if int(m.group(1)) == (b.number or 0) + 1), None
        )
        if inline is None:
            break
        head, text = text[: inline.start()].rstrip(), text[inline.start():]
        b.lines.append(head)
        if _QUOTE_OPENS.search(head):
            b.quoting = True
            break
        b.start("section", f"block:{index}", _label(patterns.start.match(text)), int(inline.group(1)))
    b.lines.append(text)
    if _QUOTE_OPENS.search(text):
        b.quoting = True


def clean(text: str) -> str:
    lines = (SPACES.sub(" ", line).strip() for line in text.split(LINE_BREAK))
    return "\n".join(line for line in lines if line)


def _label(match: re.Match) -> str:
    return f"{match.group(1)} {match.group(2)}{match.group(3) or ''}"


def _title(after_heading: str) -> str | None:
    """First caption line after the Act-number line, unless it is the enacting clause."""
    lines = after_heading.split("\n")[1:]
    return next((line for line in lines if not line.startswith("Be it enacted")), None)


def _approved_date(heading: str, units: list[StatuteUnit]) -> date | None:
    """Date printed with the Act heading; else the first 'Approved: <date>' of the attestation; else unknown."""
    sources = [heading.split("\n", 1)[0]] + [u.text for u in units if u.kind == "attestation"]
    for text in sources:
        match = _DATE.search(text)
        if match:
            return datetime.strptime(" ".join(match.groups()), "%B %d %Y").date()
    return None
