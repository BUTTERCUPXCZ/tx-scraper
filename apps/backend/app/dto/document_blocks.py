from dataclasses import dataclass, field


@dataclass(frozen=True)
class Block:
    """One ordered block of a document version, before persistence (docs/06 document_sections)."""

    block_type: str
    content: str
    section_label: str | None = None
    title_path: list[str] = field(default_factory=list)
    locator: dict = field(default_factory=dict)
