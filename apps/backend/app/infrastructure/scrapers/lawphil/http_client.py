# Copied from CaseLens backend/caselens/infrastructure/lawphil/http_client.py @ f6b28a5 (2026-10-29).
# Changes: import paths; removed `from_settings` (its CaseLens `Settings` pulls in AI modules);
# added `get_raw` and its helpers (this project's code; `get_text` is unchanged); `get_raw` takes the source's URL
# policy and name, so the E-Library fetcher reuses it (defaults: Lawphil, unchanged behaviour).
import random
import time
from collections.abc import Callable
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from urllib.parse import urljoin

import httpx

from app.exceptions import scraping
from app.infrastructure.scrapers.lawphil.domain.errors import SourceUnavailableError
from app.infrastructure.scrapers.lawphil.html_decoding import decode_html
from app.infrastructure.scrapers.lawphil.url_policy import check_lawphil_url
from app.interfaces.scraper import ScrapeResult

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}

# Rules for get_raw (docs/04, docs/11, docs/16).
_RAW_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
_REDIRECT_STATUS = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 5
MAX_BODY_BYTES = 20 * 1024 * 1024
MAX_RETRY_AFTER_SECONDS = 60.0


class _Retryable(Exception):
    def __init__(self, problem: str, retry_after: float | None = None) -> None:
        super().__init__(problem)
        self.retry_after = retry_after


class ThrottledPageClient:
    """Polite HTTP client: one request per `min_interval` seconds, retry with
    exponential backoff on timeouts, 429 and 5xx. A 404 is a normal answer (None)."""

    def __init__(
        self,
        client: httpx.Client,
        min_interval: float,
        max_retries: int,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = lambda: random.uniform(0.0, 0.5),
        url_check: Callable[[str], str] = check_lawphil_url,
        source_name: str = "Lawphil",
    ) -> None:
        self._client = client
        self._url_check = url_check  # applied to the requested URL and to every redirect hop (docs/11)
        self._source_name = source_name
        self._min_interval = min_interval
        self._max_retries = max_retries
        self._sleep = sleep
        self._clock = clock
        self._jitter = jitter
        self._last_request_at: float | None = None

    def get_raw(self, url: str) -> ScrapeResult:
        """Original bytes of one page. Redirects are followed by hand so each hop passes the
        source's URL policy; the body is capped at MAX_BODY_BYTES. Raises a `ScrapeError` subclass."""
        requested = self._url_check(url)
        current = requested
        for _ in range(MAX_REDIRECTS + 1):
            status, headers, body = self._fetch_with_retries(current)
            if status in _REDIRECT_STATUS:
                location = headers.get("location")
                if not location:
                    raise scraping.SourceUnavailableError(f"{current} redirected without Location")
                current = self._url_check(urljoin(current, location))
                continue
            if status == 404:
                raise scraping.SourceNotFoundError(f"{self._source_name} has no page at {current}")
            if status != 200:
                raise scraping.SourceUnavailableError(f"{current} returned HTTP {status}")
            return ScrapeResult(requested, current, body, headers.get("content-type", ""), status)
        raise scraping.TooManyRedirectsError(f"{requested} redirected more than {MAX_REDIRECTS} times")

    def _fetch_with_retries(self, url: str) -> tuple[int, httpx.Headers, bytes]:
        last_problem = "no attempt made"
        for attempt in range(self._max_retries + 1):
            self._wait_for_turn()
            try:
                return self._fetch_once(url)
            except _Retryable as problem:
                last_problem = str(problem)
                if problem.retry_after is not None and problem.retry_after > MAX_RETRY_AFTER_SECONDS:
                    # Waiting less than the server asked would bypass its rate limit (AGENTS.md); stop instead.
                    raise scraping.RateLimitedError(
                        f"{url}: {self._source_name} asked to wait {problem.retry_after:.0f} s ({last_problem})"
                    ) from problem
                delay = problem.retry_after if problem.retry_after is not None else 2**attempt
            if attempt < self._max_retries:
                self._sleep(delay + self._jitter())
        raise scraping.SourceUnavailableError(
            f"{url} failed after {self._max_retries + 1} attempts ({last_problem})"
        )

    def _fetch_once(self, url: str) -> tuple[int, httpx.Headers, bytes]:
        try:
            with self._client.stream("GET", url, follow_redirects=False) as response:
                status = response.status_code
                if status in _RAW_RETRYABLE_STATUS:
                    raise _Retryable(f"HTTP {status}", _retry_after_seconds(response.headers.get("retry-after")))
                body = _read_capped(response) if status == 200 else b""
                return status, response.headers, body
        except httpx.TransportError as exc:
            raise _Retryable(f"{type(exc).__name__}: {exc}") from exc
        except httpx.DecodingError as exc:
            # Corrupt compressed body: the server's fault, and retrying returns the same bytes.
            raise scraping.SourceUnavailableError(f"{url}: undecodable response body ({exc})") from exc

    def get_text(self, url: str) -> str | None:
        last_problem = "no attempt made"
        for attempt in range(self._max_retries + 1):
            self._wait_for_turn()
            try:
                response = self._client.get(url)
            except httpx.TransportError as exc:
                last_problem = f"{type(exc).__name__}: {exc}"
            else:
                if response.status_code == 200:
                    # Not response.text: that guesses UTF-8 and damages Windows-1252 pages.
                    return decode_html(response.content, response.headers.get("content-type"))
                if response.status_code == 404:
                    return None
                if response.status_code not in _RETRYABLE_STATUS:
                    raise SourceUnavailableError(f"{url} returned HTTP {response.status_code}")
                last_problem = f"HTTP {response.status_code}"

            if attempt < self._max_retries:
                self._sleep(2**attempt)  # 1s, 2s, 4s ...
        raise SourceUnavailableError(
            f"{url} failed after {self._max_retries + 1} attempts ({last_problem})"
        )

    def _wait_for_turn(self) -> None:
        if self._last_request_at is not None:
            remaining = self._last_request_at + self._min_interval - self._clock()
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at = self._clock()


def _read_capped(response: httpx.Response) -> bytes:
    declared = response.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise scraping.ResponseTooLargeError(f"{response.url} declares {declared} bytes")
    chunks: list[bytes] = []
    total = 0
    # iter_bytes undoes gzip/br transfer compression only (not charsets): the page's HTML bytes as published.
    # Counting after decompression also stops compression bombs.
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            raise scraping.ResponseTooLargeError(f"{response.url} exceeds {MAX_BODY_BYTES} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


def _retry_after_seconds(value: str | None) -> float | None:
    """Retry-After as seconds (delta or HTTP date); None when absent or unreadable. Not capped: the caller
    refuses waits above MAX_RETRY_AFTER_SECONDS rather than shortening them."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        seconds = float(value)
    else:
        try:
            seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError):
            return None
    return max(seconds, 0.0)
