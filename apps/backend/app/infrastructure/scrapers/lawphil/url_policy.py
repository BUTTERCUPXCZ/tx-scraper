from urllib.parse import urlsplit

from app.exceptions.scraping import DisallowedUrlError

ALLOWED_HOST = "lawphil.net"
ALLOWED_PATH_PREFIXES = ("/statutes/repacts/", "/judjuris/")


def check_lawphil_url(url: str) -> str:
    """Return the normalized URL (lowercase host, no fragment) or raise DisallowedUrlError.

    Applied to registry URLs and to every redirect hop (docs/11).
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

    path = parts.path
    # Reject anything that could step outside the allowed prefixes once resolved or decoded.
    if "%" in path or "\\" in path or any(seg in (".", "..") for seg in path.split("/")):
        raise DisallowedUrlError(f"unsafe path: {url!r}")
    if not path.startswith(ALLOWED_PATH_PREFIXES) or not path.endswith(".html"):
        raise DisallowedUrlError(f"path not allowed: {url!r}")

    return f"https://{ALLOWED_HOST}{path}"
