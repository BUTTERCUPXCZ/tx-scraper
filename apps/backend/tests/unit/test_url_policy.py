import pytest

from app.exceptions.scraping import DisallowedUrlError
from app.infrastructure.scrapers.lawphil.url_policy import check_lawphil_url

STATUTE = "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html"
DECISION = "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.html"


@pytest.mark.parametrize("url", [STATUTE, DECISION])
def test_accepts_statute_and_decision_pages(url):
    assert check_lawphil_url(url) == url


def test_normalizes_host_case_and_drops_fragment():
    assert check_lawphil_url("https://LawPhil.NET/judjuris/juri2009/apr2009/gr_180046_2009.html#fnt3") == DECISION


@pytest.mark.parametrize(
    "url",
    [
        "http://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://lawphil.net.evil.com/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://evil.com/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://www.lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://user:pw@lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://lawphil.net:8443/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://lawphil.net:443/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://192.0.2.1/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://[::1]/statutes/repacts/ra2016/ra_10863_2016.html",
        "https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html?utm=x",
        "https://lawphil.net/index.html",
        "https://lawphil.net/statutes/presdecs/pd1978/pd_1464_1978.html",
        "https://lawphil.net/statutes/repacts/../../admin.html",
        "https://lawphil.net/judjuris/%2e%2e/secret.html",
        "https://lawphil.net/judjuris/juri2009/apr2009/gr_180046_2009.pdf",
        "https://lawphil.net:notaport/judjuris/x.html",
        "file:///etc/passwd",
        "",
    ],
)
def test_rejects_everything_else(url):
    with pytest.raises(DisallowedUrlError):
        check_lawphil_url(url)
