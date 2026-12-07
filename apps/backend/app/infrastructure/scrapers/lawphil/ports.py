# Copied from CaseLens backend/caselens/application/ports/gateways.py @ f6b28a5 (2026-10-29).
# Changes: only `CaseParser` kept; the rest of that module pulls in unrelated CaseLens features.
from abc import ABC, abstractmethod

from app.infrastructure.scrapers.lawphil.domain.entities import Case


class CaseParser(ABC):
    """Turns one official source page into a `Case`."""

    @abstractmethod
    def parse(self, html: str, source_url: str) -> Case:
        """Raises CaseParseError if the page is not in the expected shape."""
