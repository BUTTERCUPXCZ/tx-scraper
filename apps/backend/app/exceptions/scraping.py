class ScrapeError(Exception):
    """A fetch that cannot produce a usable page. `code` is safe to store and show (docs/04)."""

    code = "scrape_error"


class DisallowedUrlError(ScrapeError):
    code = "url_not_allowed"


class SourceNotFoundError(ScrapeError):
    code = "not_found"


class SourceUnavailableError(ScrapeError):
    code = "source_unavailable"


class RateLimitedError(ScrapeError):
    """The source asked us to wait longer than we will block for; retry later, never sooner."""

    code = "rate_limited"


class TooManyRedirectsError(ScrapeError):
    code = "too_many_redirects"


class ResponseTooLargeError(ScrapeError):
    code = "response_too_large"
