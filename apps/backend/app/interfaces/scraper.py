from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ScrapeResult:
    requested_url: str
    final_url: str
    raw_bytes: bytes
    content_type: str
    status_code: int


class Scraper(Protocol):
    async def scrape(self, url: str) -> ScrapeResult:
        """Raises a `ScrapeError` subclass when no usable page is obtained."""
        ...
