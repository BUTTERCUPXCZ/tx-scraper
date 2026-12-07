import asyncio

import httpx

from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient
from app.interfaces.scraper import ScrapeResult

USER_AGENT = "tx-dataset-scraper/0.1 (local research dataset tool)"


MIN_INTERVAL_SECONDS = 1.0  # at most one lawphil.net request per second (docs/11)

class LawphilScraper:
    """`Scraper` for Lawphil (docs/04). The copied client is synchronous, so each fetch runs in a worker
    thread; one slot keeps a single request in flight, and the client keeps them >= 1 s apart."""

    def __init__(self, client: ThrottledPageClient, http: httpx.Client | None = None) -> None:
        self._client = client
        self._http = http  # owned (and closed) only when built by create()
        self._slot = asyncio.Semaphore(1)

    def close(self) -> None:
        if self._http is not None:
            self._http.close()

    @classmethod
    def create(cls, timeout_seconds: float = 30.0, min_interval: float = MIN_INTERVAL_SECONDS, max_retries: int = 3) -> "LawphilScraper":
        http = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=timeout_seconds, follow_redirects=False)
        return cls(ThrottledPageClient(http, min_interval=min_interval, max_retries=max_retries), http=http)

    async def scrape(self, url: str) -> ScrapeResult:
        async with self._slot:
            return await asyncio.to_thread(self._client.get_raw, url)
