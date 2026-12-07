import asyncio
import gzip

import httpx
import pytest

from app.exceptions import scraping
from app.infrastructure.scrapers.lawphil import http_client
from app.infrastructure.scrapers.lawphil.adapter import LawphilScraper
from app.infrastructure.scrapers.lawphil.http_client import ThrottledPageClient

URL = "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html"
PAGE = b"<html><body>caf\xe9 \x93quoted\x94</body></html>"  # Windows-1252 bytes must survive untouched


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def make_client(handler, max_retries: int = 3) -> tuple[ThrottledPageClient, FakeTime]:
    time = FakeTime()
    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = ThrottledPageClient(http, 1.0, max_retries, sleep=time.sleep, clock=time.clock, jitter=lambda: 0.25)
    return client, time


def answers(*responses: httpx.Response):
    """Handler returning the given responses in order, recording requested URLs."""
    queue = list(responses)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return queue.pop(0)

    handler.seen = seen
    return handler


def test_returns_original_bytes_final_url_status_and_content_type():
    client, _ = make_client(answers(httpx.Response(200, content=PAGE, headers={"content-type": "text/html"})))

    result = client.get_raw(URL)

    assert result.raw_bytes == PAGE
    assert (result.requested_url, result.final_url) == (URL, URL)
    assert (result.status_code, result.content_type) == (200, "text/html")


def test_gzip_transfer_encoding_is_undone_but_charset_bytes_are_not():
    response = httpx.Response(200, content=gzip.compress(PAGE), headers={"content-encoding": "gzip"})
    client, _ = make_client(answers(response))

    assert client.get_raw(URL).raw_bytes == PAGE


def test_follows_allowed_redirect_and_reports_final_url():
    moved = "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009_new.html"
    handler = answers(
        httpx.Response(301, headers={"location": "/judjuris/juri2009/apr2009/gr_180046_2009_new.html"}),
        httpx.Response(200, content=PAGE),
    )
    client, _ = make_client(handler)

    result = client.get_raw(URL)

    assert result.final_url == moved
    assert result.requested_url == URL
    assert handler.seen == [URL, moved]


@pytest.mark.parametrize(
    "location",
    ["https://evil.com/judjuris/x.html", "http://lawphil.net/judjuris/x.html", "https://lawphil.net/admin.html"],
)
def test_redirect_to_disallowed_url_is_refused_before_fetching_it(location):
    handler = answers(httpx.Response(302, headers={"location": location}))
    client, _ = make_client(handler)

    with pytest.raises(scraping.DisallowedUrlError):
        client.get_raw(URL)
    assert handler.seen == [URL]


def test_redirect_loop_stops_after_limit():
    loop = [httpx.Response(302, headers={"location": URL}) for _ in range(http_client.MAX_REDIRECTS + 1)]
    client, _ = make_client(answers(*loop))

    with pytest.raises(scraping.TooManyRedirectsError):
        client.get_raw(URL)


def test_disallowed_start_url_makes_no_request():
    handler = answers()
    client, _ = make_client(handler)

    with pytest.raises(scraping.DisallowedUrlError):
        client.get_raw("https://evil.com/judjuris/x.html")
    assert handler.seen == []


def test_404_is_not_found_and_not_retried():
    handler = answers(httpx.Response(404))
    client, _ = make_client(handler)

    with pytest.raises(scraping.SourceNotFoundError):
        client.get_raw(URL)
    assert len(handler.seen) == 1


def test_permanent_4xx_is_not_retried():
    handler = answers(httpx.Response(403))
    client, _ = make_client(handler)

    with pytest.raises(scraping.SourceUnavailableError):
        client.get_raw(URL)
    assert len(handler.seen) == 1


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_retryable_status_is_retried_with_backoff_and_jitter(status):
    client, time = make_client(answers(httpx.Response(status), httpx.Response(status), httpx.Response(200, content=PAGE)))

    assert client.get_raw(URL).raw_bytes == PAGE
    backoffs = [s for s in time.sleeps if s != 1.0]  # drop the 1 s spacing waits
    assert backoffs == [1.25, 2.25]


def test_retry_after_seconds_is_honoured():
    client, time = make_client(
        answers(httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(200, content=PAGE))
    )

    client.get_raw(URL)
    assert 7.25 in time.sleeps


@pytest.mark.parametrize("retry_after", ["86400", "61"])
def test_retry_after_longer_than_we_wait_stops_instead_of_retrying_early(retry_after):
    handler = answers(httpx.Response(429, headers={"retry-after": retry_after}), httpx.Response(200, content=PAGE))
    client, time = make_client(handler)

    with pytest.raises(scraping.RateLimitedError):
        client.get_raw(URL)
    assert len(handler.seen) == 1
    assert time.sleeps == []


def test_retry_after_at_the_limit_is_waited_out():
    client, time = make_client(
        answers(httpx.Response(429, headers={"retry-after": "60"}), httpx.Response(200, content=PAGE))
    )

    client.get_raw(URL)
    assert http_client.MAX_RETRY_AFTER_SECONDS + 0.25 in time.sleeps


def test_corrupt_compressed_body_is_a_scrape_error_and_not_retried():
    # Streamed, so decoding happens in the client's read as with a real network body.
    handler = answers(httpx.Response(200, content=iter([b"not gzip at all"]), headers={"content-encoding": "gzip"}))
    client, _ = make_client(handler)

    with pytest.raises(scraping.SourceUnavailableError):
        client.get_raw(URL)
    assert len(handler.seen) == 1


def test_gives_up_after_max_retries():
    handler = answers(*[httpx.Response(503) for _ in range(4)])
    client, _ = make_client(handler, max_retries=3)

    with pytest.raises(scraping.SourceUnavailableError):
        client.get_raw(URL)
    assert len(handler.seen) == 4


def test_transport_errors_are_retried():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectTimeout("slow", request=request)
        return httpx.Response(200, content=PAGE)

    client, _ = make_client(handler)
    assert client.get_raw(URL).raw_bytes == PAGE
    assert len(calls) == 2


def test_declared_oversize_body_is_refused(monkeypatch):
    monkeypatch.setattr(http_client, "MAX_BODY_BYTES", 10)
    client, _ = make_client(answers(httpx.Response(200, content=PAGE)))

    with pytest.raises(scraping.ResponseTooLargeError):
        client.get_raw(URL)


def test_streamed_oversize_body_is_refused_without_content_length(monkeypatch):
    monkeypatch.setattr(http_client, "MAX_BODY_BYTES", 10)

    def handler(request):
        return httpx.Response(200, content=iter([PAGE[:8], PAGE[8:]]))  # streamed: no Content-Length

    client, _ = make_client(handler)
    with pytest.raises(scraping.ResponseTooLargeError):
        client.get_raw(URL)


def test_body_of_exactly_the_cap_is_accepted(monkeypatch):
    monkeypatch.setattr(http_client, "MAX_BODY_BYTES", len(PAGE))

    def handler(request):
        return httpx.Response(200, content=iter([PAGE]))

    client, _ = make_client(handler)
    assert client.get_raw(URL).raw_bytes == PAGE


def test_requests_are_spaced_at_least_min_interval():
    client, time = make_client(answers(httpx.Response(200, content=PAGE), httpx.Response(200, content=PAGE)))

    client.get_raw(URL)
    client.get_raw(URL)
    assert time.sleeps == [1.0]


def test_async_adapter_returns_scrape_result():
    client, _ = make_client(answers(httpx.Response(200, content=PAGE)))

    result = asyncio.run(LawphilScraper(client).scrape(URL))

    assert result.raw_bytes == PAGE
