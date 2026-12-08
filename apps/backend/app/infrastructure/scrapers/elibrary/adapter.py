import asyncio
import random
import time
from collections.abc import Callable
from http.cookiejar import CookieJar, CookiePolicy

import httpx

from app.infrastructure.scrapers.elibrary.url_policy import check_elibrary_url
from app.infrastructure.scrapers.lawphil.adapter import USER_AGENT
from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient
from app.interfaces.scraper import ScrapeResult

MIN_INTERVAL_SECONDS = 1.0  # at most one elibrary.judiciary.gov.ph request per second, apart from Lawphil's (docs/11)


class _RefuseAllCookies(CookiePolicy):
    """The site sets `ci_session` and `csrf_cookie_name`; document pages load without them, so none is kept or sent."""

    netscape = True
    rfc2965 = False
    hide_cookie2 = True

    def set_ok(self, cookie, request) -> bool:
        return False

    def return_ok(self, cookie, request) -> bool:
        return False

    def domain_return_ok(self, domain, request) -> bool:
        return False

    def path_return_ok(self, path, request) -> bool:
        return False


def elibrary_http_client(timeout_seconds: float = 30.0, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """The E-Library's own connection pool: the project User-Agent, no automatic redirects (each hop is checked by
    the URL policy), and a cookie jar that stores nothing. `transport` is for tests."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_seconds,
        follow_redirects=False,
        cookies=CookieJar(policy=_RefuseAllCookies()),
        transport=transport,
    )


class ElibraryScraper:
    """`Scraper` for the Supreme Court E-Library, the fallback source for Republic Acts missing from Lawphil
    (docs/SPEC-elibrary-fallback.md). Same rules as Lawphil, own throttle: one request in flight, >= 1 s apart,
    30 s timeout, 3 retries honouring Retry-After, 20 MiB cap, at most 5 checked redirects."""

    def __init__(self, client: ThrottledPageClient, http: httpx.Client | None = None) -> None:
        self._client = client
        self._http = http  # owned (and closed) only when built by create()
        self._slot = asyncio.Semaphore(1)

    def close(self) -> None:
        if self._http is not None:
            self._http.close()

    @staticmethod
    def page_client(
        http: httpx.Client,
        min_interval: float = MIN_INTERVAL_SECONDS,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = lambda: random.uniform(0.0, 0.5),
    ) -> ThrottledPageClient:
        return ThrottledPageClient(
            http, min_interval, max_retries, sleep=sleep, clock=clock, jitter=jitter,
            url_check=check_elibrary_url, source_name="E-Library",
        )

    @classmethod
    def create(cls, timeout_seconds: float = 30.0, min_interval: float = MIN_INTERVAL_SECONDS, max_retries: int = 3) -> "ElibraryScraper":
        http = elibrary_http_client(timeout_seconds)
        return cls(cls.page_client(http, min_interval=min_interval, max_retries=max_retries), http=http)

    async def scrape(self, url: str) -> ScrapeResult:
        async with self._slot:
            return await asyncio.to_thread(self._client.get_raw, url)
