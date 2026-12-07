"""Local API: auth, error envelope, pagination and the job routes with the in-process runner (fake Lawphil)."""
import time

import pytest
from fastapi.testclient import TestClient

from app.infrastructure.storage.runner_lock import RunnerBusyError, runner_lock
from app.main import create_app
from app.models import ScrapingJob

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
GR = ["G.R. No. 148263", "G.R. No. 173931", "G.R. No. 180046"]


@pytest.fixture
def client(settings, decisions, lawphil, engine):
    app = create_app(settings, api_token=TOKEN, scraper=lawphil.scraper(), shutdown_grace_seconds=2)
    with TestClient(app) as test_client:
        yield test_client


def wait_terminal(client, job_id, timeout=10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/v1/scraping/jobs/{job_id}", headers=AUTH).json()
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} still {job['status']}")


# -- auth and envelope ------------------------------------------------------------------------


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": f"Basic {TOKEN}"}])
def test_operational_routes_need_the_token(client, headers):
    response = client.get("/api/v1/scraping/jobs", headers=headers)
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "token_invalid" and body["request_id"] == response.headers["X-Request-ID"]
    assert TOKEN not in response.text


def test_health_stays_open(client):
    assert client.get("/api/v1/health").status_code == 200


def test_unknown_route_and_schema_errors_use_the_envelope(client):
    missing = client.get("/api/v1/nope", headers=AUTH)
    assert (missing.status_code, missing.json()["code"]) == (404, "not_found")
    bad = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": "x"})
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_request")
    assert bad.json()["details"]["fields"][0]["location"] == ["body", "registry_ids"]


@pytest.mark.parametrize("query", ["limit=0", "limit=201", "offset=-1"])
def test_pagination_bounds(client, query):
    assert client.get(f"/api/v1/scraping/jobs?{query}", headers=AUTH).status_code == 422


def test_cors_allows_only_the_desktop_origins(client):
    def preflight(origin):
        return client.options("/api/v1/scraping/jobs", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization",
        })
    assert preflight("tauri://localhost").headers.get("access-control-allow-origin") == "tauri://localhost"
    assert "access-control-allow-origin" not in preflight("https://evil.example").headers


def test_unexpected_errors_hide_details(client, monkeypatch):
    monkeypatch.setattr(client.app.state.jobs, "count_jobs", lambda: 1 / 0)
    real_client = TestClient(client.app, raise_server_exceptions=False)  # sees what the desktop app would see
    response = real_client.get("/api/v1/scraping/jobs", headers=AUTH)
    assert (response.status_code, response.json()["code"]) == (500, "internal_error")
    assert "ZeroDivisionError" not in response.text and response.json()["request_id"]


# -- jobs -------------------------------------------------------------------------------------


def test_create_runs_in_the_background_and_reports_progress(client, decisions):
    response = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [decisions[g] for g in GR]})
    assert response.status_code == 202
    job = wait_terminal(client, response.json()["job_id"])

    assert (job["status"], job["total"], job["done"], job["succeeded"]) == ("completed", 3, 3, 3)
    page = client.get(f"/api/v1/scraping/jobs/{job['job_id']}/items?limit=2&offset=1", headers=AUTH).json()
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 1)
    assert [i["identifier"] for i in page["items"]] == GR[1:]
    listing = client.get("/api/v1/scraping/jobs", headers=AUTH).json()
    assert listing["total"] == 1 and listing["items"][0]["job_id"] == job["job_id"]


@pytest.mark.parametrize(
    "ids, status, code",
    [([], 400, "empty_selection"), ([1, 1], 400, "duplicate_selection"), ([9999], 400, "unknown_registry_entry")],
)
def test_bad_selections(client, ids, status, code):
    response = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": ids})
    assert (response.status_code, response.json()["code"]) == (status, code)


def test_second_job_while_active_is_409(client, decisions, session_factory):
    with session_factory.begin() as session:  # a job the runner has not picked up yet
        session.add(ScrapingJob(status="running", total=1))
    response = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [decisions[GR[0]]]})
    assert (response.status_code, response.json()["code"]) == (409, "job_active")


def test_unknown_job_is_404(client):
    for path in ("/api/v1/scraping/jobs/999", "/api/v1/scraping/jobs/999/items"):
        response = client.get(path, headers=AUTH)
        assert (response.status_code, response.json()["code"]) == (404, "job_not_found")


def test_cancel_and_retry(client, decisions, lawphil):
    lawphil.fail["gr_173931_2009.html"] = 404
    job_id = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [decisions[g] for g in GR]}).json()["job_id"]
    assert wait_terminal(client, job_id)["status"] == "partial_failed"
    cancel = client.post(f"/api/v1/scraping/jobs/{job_id}/cancel", headers=AUTH)
    assert (cancel.status_code, cancel.json()["code"]) == (409, "job_not_active")

    lawphil.fail.clear()
    retry = client.post(f"/api/v1/scraping/jobs/{job_id}/retry", headers=AUTH)
    assert retry.status_code == 202
    retried = wait_terminal(client, retry.json()["job_id"])
    assert (retried["status"], retried["total"]) == ("completed", 1)


def test_startup_recovers_and_holds_the_runner_lock(settings, decisions, lawphil, session_factory):
    with session_factory.begin() as session:  # left behind by a crashed run
        session.add(ScrapingJob(status="running", total=1))
    app = create_app(settings, api_token=TOKEN, scraper=lawphil.scraper(), shutdown_grace_seconds=1)
    with TestClient(app) as client:
        assert client.get("/api/v1/scraping/jobs/1", headers=AUTH).json()["status"] == "interrupted"
        with pytest.raises(RunnerBusyError):
            with runner_lock(settings.runner_lock_path):
                pass
    with runner_lock(settings.runner_lock_path):
        pass  # released on shutdown


def test_startup_without_token_fails(settings, monkeypatch):
    monkeypatch.delenv("TXDS_API_TOKEN", raising=False)
    from app.config.settings import ConfigurationError

    with pytest.raises(ConfigurationError):
        with TestClient(create_app(settings)):
            pass


def test_requests_before_startup_are_refused_even_with_an_empty_bearer(settings):
    """Until startup sets the token the expected token is empty; an empty bearer must not match it."""
    client = TestClient(create_app(settings, api_token=TOKEN), raise_server_exceptions=False)  # lifespan not run
    response = client.get("/api/v1/scraping/jobs", headers={"Authorization": "Bearer "})
    assert response.status_code == 401
