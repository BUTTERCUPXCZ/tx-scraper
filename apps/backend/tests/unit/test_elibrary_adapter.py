"""E-Library fetcher: the shared polite client with the E-Library URL policy, its own throttle and no cookies
(docs/SPEC-elibrary-fallback.md, New behavior 4)."""
import asyncio

import httpx
import pytest

from app.exceptions import scraping
from app.infrastructure.scrapers.elibrary.adapter import ElibraryScraper, elibrary_http_client
from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient

URL = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"
PAGE = b"<html><body><div class='single_content'>caf\xc3\xa9</div></body></html>"


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def answers(*responses: httpx.Response):
    """Handler returning the given responses in order, recording each request."""
    queue = list(responses)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return queue.pop(0)

    handler.seen = seen
    return handler


def make_scraper(handler, max_retries: int = 3) -> tuple[ElibraryScraper, httpx.Client, FakeTime]:
    time = FakeTime()
    http = elibrary_http_client(timeout_seconds=30.0, transport=httpx.MockTransport(handler))
    client = ElibraryScraper.page_client(http, max_retries=max_retries, sleep=time.sleep, clock=time.clock, jitter=lambda: 0.25)
    return ElibraryScraper(client), http, time


def fetch(scraper: ElibraryScraper, url: str = URL):
    return asyncio.run(scraper.scrape(url))


def test_returns_original_bytes_final_url_and_content_type():
    scraper, _, _ = make_scraper(answers(httpx.Response(200, content=PAGE, headers={"content-type": "text/html"})))
    result = fetch(scraper)
    assert (result.raw_bytes, result.requested_url, result.final_url) == (PAGE, URL, URL)
    assert (result.status_code, result.content_type) == (200, "text/html")


@pytest.mark.parametrize(
    "url",
    [
        "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/1/68014",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocsfriendly/2/68014",
    ],
)
def test_a_url_outside_the_policy_makes_no_request(url):
    handler = answers()
    scraper, _, _ = make_scraper(handler)
    with pytest.raises(scraping.DisallowedUrlError):
        fetch(scraper, url)
    assert handler.seen == []


def test_redirect_to_another_host_is_refused_before_fetching_it():
    handler = answers(httpx.Response(302, headers={"location": "https://evil.example/thebookshelf/showdocs/2/68014"}))
    scraper, _, _ = make_scraper(handler)
    with pytest.raises(scraping.DisallowedUrlError):
        fetch(scraper)
    assert [str(r.url) for r in handler.seen] == [URL]


def test_redirect_within_the_policy_is_followed():
    moved = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68015"
    handler = answers(httpx.Response(301, headers={"location": "/thebookshelf/showdocs/2/68015"}), httpx.Response(200, content=PAGE))
    scraper, _, _ = make_scraper(handler)
    assert fetch(scraper).final_url == moved


def test_404_is_not_found_names_the_e_library_and_is_not_retried():
    handler = answers(httpx.Response(404))
    scraper, _, _ = make_scraper(handler)
    with pytest.raises(scraping.SourceNotFoundError, match="E-Library"):
        fetch(scraper)
    assert len(handler.seen) == 1


def test_429_with_retry_after_is_waited_out_then_retried():
    handler = answers(httpx.Response(429, headers={"retry-after": "2"}), httpx.Response(200, content=PAGE))
    scraper, _, time = make_scraper(handler)
    assert fetch(scraper).raw_bytes == PAGE
    assert 2.25 in time.sleeps and len(handler.seen) == 2


def test_retry_after_beyond_the_limit_stops_and_names_the_e_library():
    scraper, _, _ = make_scraper(answers(httpx.Response(503, headers={"retry-after": "3600"})))
    with pytest.raises(scraping.RateLimitedError, match="E-Library asked to wait"):
        fetch(scraper)


def test_cookies_the_site_sets_are_never_stored_or_sent_back():
    handler = answers(
        httpx.Response(200, content=PAGE, headers=[("set-cookie", "ci_session=abc; path=/"), ("set-cookie", "csrf_cookie_name=x")]),
        httpx.Response(200, content=PAGE),
    )
    scraper, http, _ = make_scraper(handler)
    fetch(scraper)
    fetch(scraper, "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68015")
    assert "cookie" not in handler.seen[1].headers
    assert len(http.cookies.jar) == 0


def test_requests_are_spaced_at_least_one_second():
    scraper, _, time = make_scraper(answers(httpx.Response(200, content=PAGE), httpx.Response(200, content=PAGE)))
    fetch(scraper)
    fetch(scraper)
    assert time.sleeps == [1.0]


def test_create_builds_a_client_with_the_project_user_agent_and_no_auto_redirects():
    scraper = ElibraryScraper.create()
    try:
        http = scraper._http
        assert http.headers["user-agent"].startswith("tx-dataset-scraper/")
        assert http.follow_redirects is False
        assert isinstance(scraper._client, ThrottledPageClient)
    finally:
        scraper.close()
