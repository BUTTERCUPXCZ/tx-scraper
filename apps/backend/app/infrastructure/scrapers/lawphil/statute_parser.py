"""Parses a Lawphil Republic Act page into ordered units (docs/04 "Acts"). New code, not copied from CaseLens.

Page shape (all eras seen, 1963–2024): Lawphil chrome, then one main <blockquote> holding the Act as <p> and
<table> blocks, ending with the footer <a class="id">The Lawphil Project …</a>. Lawphil hides watermarks in
<cite> elements (`1avvphil.ñet`, `ℒαwρhi৷`, …); those and scripts are removed, legal wording never is.

Units, in page order: caption (heading, title, enacting clause), heading (BOOK/PART/TITLE/CHAPTER/ARTICLE I),
section (`Section N.` / `SEC. N.` / `Article N.`), attestation (from `Approved` after the last section:
signatories, legislative history) and annex (after an `ANNEX` marker). Text quoted after "to read as follows"
stays inside the amending section. A page without the expected shape raises StatuteLayoutError: never guessed.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from selectolax.lexbor import LexborHTMLParser, LexborNode

PARSER_VERSION = "lawphil-statute/2"  # /2: a section label missing its period ("Section 8 Funding Scheme. -")

_SPACES = re.compile(r"[\s\u00a0]+")
_LINE_BREAK = "\x1e"  # stands for <br> until text is cleaned; raw newlines in HTML are only spaces
_ACT_HEADING = re.compile(r"\bREPUBLIC\s+ACT\s+NO\.?\s*(\d+)", re.I)
_DATE = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})"
)
# An own section starts a block: label, number, period. A leading quote mark means quoted (amendment) text.
# The label ends with a period, or (a Lawphil typo, RA 7227 "Section 8 Funding Scheme. - ...") with no period but
# followed by a capitalised heading that ends in a period and a dash; "Section 8 of this Act ..." never matches.
_SECTION = re.compile(
    r"^(Section|SECTION|SEC\.|Sec\.|Article|ARTICLE)\s*(\d+)(-?[A-Z])?(?:\s*(?P<period>\.)|\s+(?=[A-Z][^.]{0,100}\.\s*[-\u2013\u2014]))"
)
# Lawphil sometimes drops the <p> before a section: "…reasonable. SEC. 1145. Disposition …" (RA 10863).
_INLINE_SECTION = re.compile(r"(?<=[.:;\"”] )SEC\.\s*(\d+)\s*\.")
_LEVELS = ("BOOK", "PART", "TITLE", "SUBTITLE", "CHAPTER", "ARTICLE")
_HEADING = re.compile(rf"^({'|'.join(_LEVELS)})\s+([IVXLCDM]+|\d+|[A-Z]+)\b", re.I)
_QUOTE_OPENS = re.compile(r"\bto\s+read\s+as\s+follows\b", re.I)
_ATTESTATION = re.compile(r"^Approved\b")
_ANNEX = re.compile(r"^(ANNEX|APPENDIX|SCHEDULE)(\s+[A-Z0-9]+)?$")


class StatuteLayoutError(Exception):
    """The page does not match a known Lawphil Act layout; collection must quarantine, not guess."""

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
        blocks = _blocks(main)
        units = self._units(blocks)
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

    def _units(self, blocks: list[tuple[str, bool]]) -> list[StatuteUnit]:
        b = _Builder()
        for index, (text, centered) in enumerate(blocks):
            locator = f"block:{index}"
            section = _SECTION.match(text)
            last = b.last_section
            if b.kind == "annex" or (b.kind == "attestation" and not _ANNEX.match(text)):
                b.lines.append(text)
            elif b.kind == "attestation":
                b.start("annex", locator)
                b.lines.append(text)
            elif section and (not b.quoting or int(section.group(2)) == (last or 0) + 1) and (
                section.group("period") or int(section.group(2)) == (last or 0) + 1  # no period: only the next number
            ):
                b.start("section", locator, _label(section), int(section.group(2)))
                self._section_text(b, text, index)
            elif b.quoting:
                b.lines.append(text)
            elif last is not None and _ATTESTATION.match(text):
                b.start("attestation", locator)
                b.lines.append(text)
            elif centered and _HEADING.match(text) and len(text) <= 300:
                level = _LEVELS.index(_HEADING.match(text).group(1).upper())
                b.start("heading", locator)
                b.path = [(lv, t) for lv, t in b.path if lv < level] + [(level, " ".join(text.split()))]
                b.lines.append(text)
            elif b.kind == "section":
                self._section_text(b, text, index)
            else:
                b.lines.append(text)  # caption, or text under a heading before its first section
        b.flush()
        return b.units

    @staticmethod
    def _section_text(b: _Builder, text: str, index: int) -> None:
        """Append text to the current section, splitting off a section Lawphil glued into the paragraph."""
        while not b.quoting:
            inline = next(
                (m for m in _INLINE_SECTION.finditer(text) if int(m.group(1)) == (b.number or 0) + 1), None
            )
            if inline is None:
                break
            head, text = text[: inline.start()].rstrip(), text[inline.start():]
            b.lines.append(head)
            if _QUOTE_OPENS.search(head):
                b.quoting = True
                break
            b.start("section", f"block:{index}", _label(_SECTION.match(text)), int(inline.group(1)))
        b.lines.append(text)
        if _QUOTE_OPENS.search(text):
            b.quoting = True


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


def _clean(text: str) -> str:
    lines = (_SPACES.sub(" ", line).strip() for line in text.split(_LINE_BREAK))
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
