"""E-Library fallback through the local API (docs/SPEC-elibrary-fallback.md, Task 8): the fallback address is set and
cleared with PATCH /registry/{id}, and documents, versions and job items name the source their page came from."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.integration.test_api_jobs import AUTH, TOKEN, wait_terminal
from tests.integration.test_collect_elibrary_fallback import FALLBACK, LAWPHIL_PAGE, FakeElibrary


@pytest.fixture
def elibrary() -> FakeElibrary:
    return FakeElibrary()


@pytest.fixture
def client(settings, decisions, lawphil, elibrary, engine):
    app = create_app(
        settings, api_token=TOKEN, scraper=lawphil.scraper(), fallback_scraper=elibrary.scraper(), shutdown_grace_seconds=2
    )
    with TestClient(app) as c:
        yield c


def patch(client, registry_id: int, body: dict):
    return client.patch(f"/api/v1/registry/{registry_id}", headers=AUTH, json=body)


def get(client, path: str):
    response = client.get(f"/api/v1{path}", headers=AUTH)
    assert response.status_code == 200, response.text
    return response.json()


def collect(client, registry_id: int) -> int:
    job = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [registry_id]}).json()
    assert wait_terminal(client, job["job_id"])["status"] == "completed"
    return job["job_id"]


def test_registry_entries_show_the_fallback_address(client, decisions):
    entry = get(client, f"/registry/{decisions['RA 10863']}")
    assert entry["fallback_url"] is None


def test_patch_sets_normalizes_and_clears_the_fallback_address(client, decisions):
    ra = decisions["RA 10863"]
    response = patch(client, ra, {"fallback_url": "https://ELIBRARY.judiciary.gov.ph/thebookshelf/showdocs/2/68014"})
    assert response.status_code == 200 and response.json()["fallback_url"] == FALLBACK
    assert get(client, f"/registry/{ra}")["fallback_url"] == FALLBACK

    other = patch(client, ra, {"priority": "P1"})  # a PATCH without the field leaves it as it is
    assert other.json()["fallback_url"] == FALLBACK

    cleared = patch(client, ra, {"fallback_url": None})
    assert cleared.status_code == 200 and cleared.json()["fallback_url"] is None


@pytest.mark.parametrize(
    "url, reason",
    [
        ("http://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014", "not HTTPS"),
        ("https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/1/68014", "path not allowed"),
        ("https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html", "host not allowed"),
        ("https://elibrary.judiciary.gov.ph/thebookshelf/showdocs/2/68014?x=1", "query"),
    ],
)
def test_an_address_outside_the_e_library_policy_is_refused_with_the_reason(client, decisions, url, reason):
    response = patch(client, decisions["RA 10863"], {"fallback_url": url})
    assert (response.status_code, response.json()["code"]) == (400, "invalid_registry_entry")
    assert reason in response.json()["message"]
    assert get(client, f"/registry/{decisions['RA 10863']}")["fallback_url"] is None


def test_a_decision_cannot_get_a_fallback_address(client, decisions):
    response = patch(client, decisions["G.R. No. 180046"], {"fallback_url": FALLBACK})
    assert response.status_code == 400 and "Republic Acts" in response.json()["message"]


def test_a_version_from_the_fallback_names_its_source_everywhere(client, decisions, lawphil):
    ra = decisions["RA 10863"]
    lawphil.fail[LAWPHIL_PAGE] = 404
    assert patch(client, ra, {"fallback_url": FALLBACK}).status_code == 200

    job_id = collect(client, ra)

    item = get(client, f"/scraping/jobs/{job_id}/items")["items"][0]
    assert (item["status"], item["source_key"]) == ("collected", "elibrary")
    document = get(client, f"/documents/{get(client, f'/registry/{ra}')['document_id']}")
    assert document["source_key"] == "elibrary"
    version = get(client, f"/versions/{document['current_version_id']}")
    assert (version["source_key"], version["source_url"], version["parser_version"]) == (
        "elibrary", FALLBACK, "elibrary-statute/1"
    )
    assert [v["source_key"] for v in get(client, f"/documents/{document['id']}/versions")] == ["elibrary"]


def test_lawphil_versions_and_items_say_lawphil_and_unfinished_items_say_nothing(client, decisions, lawphil):
    ra = decisions["RA 10863"]
    job_id = collect(client, ra)

    assert get(client, f"/scraping/jobs/{job_id}/items")["items"][0]["source_key"] == "lawphil"
    document = get(client, f"/documents/{get(client, f'/registry/{ra}')['document_id']}")
    assert document["source_key"] == "lawphil"

    gr = decisions["G.R. No. 183905"]
    lawphil.fail[get(client, f"/registry/{gr}")["target_url"].rsplit("/", 1)[-1]] = 404
    job = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [gr]}).json()
    wait_terminal(client, job["job_id"])
    failed = get(client, f"/scraping/jobs/{job['job_id']}/items")["items"][0]
    assert failed["version_id"] is None and failed["source_key"] is None


def test_an_approved_e_library_version_is_exported_like_any_other(client, decisions, lawphil, settings):
    """Task 9: schema 1.2 records carry source_key; the manifest lists the sources used."""
    import json

    from tests.integration.test_api_exports import export

    ra = decisions["RA 10863"]
    lawphil.fail[LAWPHIL_PAGE] = 404
    patch(client, ra, {"fallback_url": FALLBACK})
    collect(client, ra)
    version_id = get(client, f"/registry/{ra}")["current_version_id"]
    review = client.post(f"/api/v1/versions/{version_id}/review", headers=AUTH,
                         json={"reviewer_label": "M. Santos", "decision": "approved", "reason": None})
    assert review.status_code == 200, review.text

    view = export(client, [version_id], "jsonl")

    assert view["status"] == "completed", view["error"]
    manifest = view["manifest"]
    assert (manifest["schema_version"], manifest["sources"]) == ("1.2", ["elibrary"])
    assert manifest["documents"][0]["source_url"] == FALLBACK
    rows = [json.loads(line) for line in (settings.data_dir / view["relative_path"] / "records.jsonl").read_text("utf-8").splitlines()]
    assert len(rows) == get(client, f"/versions/{version_id}")["section_count"]
    assert {(r["source_key"], r["source_url"]) for r in rows} == {("elibrary", FALLBACK)}
