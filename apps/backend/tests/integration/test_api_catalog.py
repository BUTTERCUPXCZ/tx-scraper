"""Local API read/write routes for registry, documents, versions and the dashboard, on data collected through the
API's own job runner from the saved pages."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.integration.test_api_jobs import AUTH, TOKEN, wait_terminal

GR = ["G.R. No. 148263", "G.R. No. 173931", "G.R. No. 180046"]


@pytest.fixture
def client(settings, decisions, lawphil, engine):
    original = lawphil.handler

    def serve(request: httpx.Request) -> httpx.Response:  # 173931's address serves 180046's page: quarantined
        if "gr_173931" in request.url.path:
            request = httpx.Request("GET", str(request.url).replace("gr_173931", "gr_180046"))
        return original(request)

    lawphil.handler = serve
    with TestClient(create_app(settings, api_token=TOKEN, scraper=lawphil.scraper(), shutdown_grace_seconds=2)) as c:
        ids = [decisions[g] for g in GR] + [decisions["RA 10863"]]
        job = c.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": ids}).json()
        assert wait_terminal(c, job["job_id"])["status"] == "partial_failed"
        yield c


def get(client, path, **params):
    response = client.get(f"/api/v1{path}", headers=AUTH, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_every_route_but_health_needs_the_token(client):
    operations = [(m.upper(), p) for p, item in client.app.openapi()["paths"].items() for m in item]
    assert len(operations) >= 19
    for method, path in operations:
        if path == "/api/v1/health":
            continue
        concrete = path.replace("{job_id}", "1").replace("{registry_id}", "1").replace("{document_id}", "1").replace("{version_id}", "1")
        response = client.request(method, concrete)
        assert response.status_code == 401, (method, concrete, response.status_code)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_registry_shows_collection_state_and_filters(client, decisions):
    page = get(client, "/registry")
    states = {e["identifier"]: e["collection_state"] for e in page["items"]}
    assert states == {
        "G.R. No. 148263": "collected", "G.R. No. 173931": "quarantined", "G.R. No. 180046": "collected",
        "G.R. No. 183905": "not_collected", "G.R. No. 211972": "not_collected", "RA 10863": "collected",
    }
    assert page["total"] == 6
    assert [e["identifier"] for e in get(client, "/registry", document_type="republic_act")["items"]] == ["RA 10863"]
    assert [e["identifier"] for e in get(client, "/registry", q="1839")["items"]] == ["G.R. No. 183905"]
    assert get(client, "/registry", limit=2, offset=4)["items"][0]["identifier"] == "G.R. No. 211972"
    assert get(client, "/sources")[0]["key"] == "lawphil"
    assert get(client, "/registry/links") == []


def test_failed_fetch_shows_as_failed(settings, decisions, lawphil, engine):
    lawphil.fail["gr_148263_2009.html"] = 404
    with TestClient(create_app(settings, api_token=TOKEN, scraper=lawphil.scraper(), shutdown_grace_seconds=2)) as c:
        job = c.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [decisions[GR[0]]]}).json()
        wait_terminal(c, job["job_id"])
        assert get(c, f"/registry/{decisions[GR[0]]}")["collection_state"] == "failed"


def test_create_and_edit_registry_entries(client):
    new = {"document_type": "republic_act", "identifier": "RA 9280", "year": 2004, "category": "core_customs",
           "priority": "P1", "target_url": "https://lawphil.net/statutes/repacts/ra2004/ra_9280_2004.html"}
    created = client.post("/api/v1/registry", headers=AUTH, json=new)
    assert created.status_code == 201 and created.json()["collection_state"] == "not_collected"
    entry_id = created.json()["id"]

    duplicate = client.post("/api/v1/registry", headers=AUTH, json=new)
    assert (duplicate.status_code, duplicate.json()["code"]) == (409, "registry_entry_exists")
    wrong_url = client.post("/api/v1/registry", headers=AUTH, json=new | {"identifier": "RA 9281"})
    assert (wrong_url.status_code, wrong_url.json()["code"]) == (400, "invalid_registry_entry")
    off_site = client.post("/api/v1/registry", headers=AUTH, json=new | {"target_url": "https://evil.example/ra_9280_2004.html"})
    assert off_site.status_code == 400

    moved = client.patch(f"/api/v1/registry/{entry_id}", headers=AUTH,
                         json={"target_url": "https://LAWPHIL.net/statutes/repacts/ra2004/ra_9280_2004.html"})
    assert moved.json()["target_url"] == new["target_url"]  # stored as the URL policy normalizes it
    patched = client.patch(f"/api/v1/registry/{entry_id}", headers=AUTH, json={"enabled": False, "priority": "P0"})
    assert (patched.json()["enabled"], patched.json()["priority"]) == (False, "P0")
    for body, status in (({"target_url": "https://lawphil.net/statutes/repacts/ra2004/ra_1_2004.html"}, 400),
                         ({"priority": "P9"}, 400), ({"enabled": None}, 400), ({"identifier": "RA 1"}, 422)):
        assert client.patch(f"/api/v1/registry/{entry_id}", headers=AUTH, json=body).status_code == status, body
    assert client.patch("/api/v1/registry/9999", headers=AUTH, json={"enabled": True}).status_code == 404


def test_documents_versions_sections_and_checks(client, decisions):
    documents = get(client, "/documents")
    assert documents["total"] == 4
    act = get(client, "/documents", document_type="republic_act")["items"][0]
    assert (act["identifier"], act["collection_state"], act["version_count"]) == ("RA 10863", "collected", 1)
    assert get(client, "/documents", q="customs")["items"][0]["identifier"] == "RA 10863"

    versions = get(client, f"/documents/{act['id']}/versions")
    assert len(versions) == 1 and versions[0]["is_current"] and versions[0]["failed_checks"] == []
    version_id = versions[0]["id"]
    assert get(client, f"/versions/{version_id}")["parser_version"] == "lawphil-statute/2"

    first = get(client, f"/versions/{version_id}/sections", limit=3)
    assert [s["ordinal"] for s in first["items"]] == [1, 2, 3] and first["items"][0]["block_type"] == "caption"
    assert first["total"] == versions[0]["section_count"]
    checks = {c["check_key"]: c["outcome"] for c in get(client, f"/versions/{version_id}/validations")}
    assert checks["fidelity"] == "pass" and checks["coverage"] == "pass"


def test_quarantined_version_is_listed_with_its_failed_checks(client):
    doc = next(d for d in get(client, "/documents")["items"] if d["identifier"] == "G.R. No. 173931")
    assert (doc["collection_state"], doc["current_version_id"]) == ("quarantined", None)
    version = get(client, f"/documents/{doc['id']}/versions")[0]
    assert (version["is_current"], version["failed_checks"]) == (False, ["identity"])


def test_raw_preview_is_a_text_window(client):
    act = get(client, "/documents", document_type="republic_act")["items"][0]
    version_id = get(client, f"/documents/{act['id']}/versions")[0]["id"]
    first = get(client, f"/versions/{version_id}/raw", length=100)
    assert first["text"].lstrip().lower().startswith("<!doctype") or first["text"].lstrip().startswith("<")
    assert len(first["text"]) == 100 and first["total_characters"] > 300_000
    later = get(client, f"/versions/{version_id}/raw", start=100, length=50)
    assert later["start"] == 100 and len(later["text"]) == 50
    assert client.get(f"/api/v1/versions/{version_id}/raw?length=200001", headers=AUTH).status_code == 422


@pytest.mark.parametrize("path, code", [
    ("/documents/999", "document_not_found"), ("/documents/999/versions", "document_not_found"),
    ("/versions/999", "version_not_found"), ("/versions/999/sections", "version_not_found"),
    ("/versions/999/validations", "version_not_found"), ("/versions/999/raw", "version_not_found"),
    ("/registry/999", "registry_entry_not_found"),
])
def test_unknown_ids_are_404(client, path, code):
    response = client.get(f"/api/v1{path}", headers=AUTH)
    assert (response.status_code, response.json()["code"]) == (404, code)


def test_dashboard_summary(client):
    summary = get(client, "/dashboard/summary")
    assert summary == {
        "registry_total": 6, "enabled": 6, "approved": 0,
        "by_state": {"not_collected": 2, "collected": 3, "quarantined": 1, "failed": 0},
        "by_document_type": {"decision": 5, "republic_act": 1}, "active_job_id": None,
    }
