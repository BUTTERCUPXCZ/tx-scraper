import re
from urllib.parse import urlsplit

from app.exceptions.scraping import DisallowedUrlError

ALLOWED_HOST = "elibrary.judiciary.gov.ph"
# Republic Acts only (bookshelf category 2); decisions (category 1) are a later delta. The id has no leading zero, so
# one document has exactly one accepted address.
_REPUBLIC_ACT_PATH = re.compile(r"/thebookshelf/showdocs/2/[1-9][0-9]*")


def check_elibrary_url(url: str) -> str:
    """Return the normalized URL (lowercase host, no fragment) or raise DisallowedUrlError.

    Applied to registry fallback URLs and to every redirect hop (docs/11).
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise DisallowedUrlError(f"malformed URL: {url!r}") from exc

    if parts.scheme != "https":
        raise DisallowedUrlError(f"not HTTPS: {url!r}")
    if parts.username is not None or parts.password is not None:
        raise DisallowedUrlError(f"credentials in URL: {url!r}")
    if port is not None:
        raise DisallowedUrlError(f"explicit port: {url!r}")
    if parts.hostname != ALLOWED_HOST:
        raise DisallowedUrlError(f"host not allowed: {url!r}")
    if parts.query:
        raise DisallowedUrlError(f"query string not allowed: {url!r}")
    # fullmatch on a digits-only pattern also rules out '%', '\\', '.' and '..' segments.
    if not _REPUBLIC_ACT_PATH.fullmatch(parts.path):
        raise DisallowedUrlError(f"path not allowed: {url!r}")

    return f"https://{ALLOWED_HOST}{parts.path}"
