import pytest

from app.exceptions.scraping import DisallowedUrlError
from app.infrastructure.scrapers.elibrary.url_policy import check_elibrary_url

RA_10863 = "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014"


def test_accepts_a_republic_act_page():
    assert check_elibrary_url(RA_10863) == RA_10863


def test_normalizes_host_case_and_drops_fragment():
    assert check_elibrary_url("https://ELibrary.Judiciary.GOV.ph/thebookshelf/showdocs/2/68014#sec100") == RA_10863


@pytest.mark.parametrize(
    "url",
    [
        "http://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
        "https://elibrary.judiciary.gov.ph.evil.com/thebookshelf/showdocs/2/68014",
        "https://evil.com/thebookshelf/showdocs/2/68014",
        "https://www.elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
        "https://judiciary.gov.ph/thebookshelf/showdocs/2/68014",
        "https://user:pw@elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014",
        "https://elibrary.judiciary.gov.ph:8443/thebookshelf/showdocs/2/68014",
        "https://elibrary.judiciary.gov.ph:443/thebookshelf/showdocs/2/68014",
        "https://elibrary.judiciary.gov.ph:notaport/thebookshelf/showdocs/2/68014",
        "https://192.0.2.1/thebookshelf/showdocs/2/68014",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014?print=1",
        # printer-friendly view: a different page, not the one the spec allows
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocsfriendly/2/68014",
        # category 1 is decisions; only Republic Acts (2) are in scope
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/1/68014",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/10/68014",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/abc",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014/",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/068014",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014/extra",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/../1/68014",
        "https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/%36%38%30%31%34",
        "https://elibrary.judiciary.gov.ph/thebookshelf/2",
        "https://elibrary.judiciary.gov.ph/",
        "file:///etc/passwd",
        "",
    ],
)
def test_rejects_everything_else(url):
    with pytest.raises(DisallowedUrlError):
        check_elibrary_url(url)
