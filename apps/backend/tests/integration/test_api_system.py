from sqlalchemy import text
from tests.integration.test_api_jobs import AUTH, TOKEN
from fastapi.testclient import TestClient

from app.main import create_app


def test_first_run_loads_the_registry_and_reports_the_data_folder(settings, lawphil):
    with TestClient(create_app(settings, api_token=TOKEN, scraper=lawphil.scraper())) as client:
        before = client.get("/api/v1/system/info", headers=AUTH).json()
        assert before == {"version": before["version"], "data_dir": str(settings.data_dir), "seconds_per_page": 1.0,
                          "registry_entries": 0}
        first = client.post("/api/v1/registry/seed", headers=AUTH).json()
        assert (first["entries_added"], first["links_added"]) == (37, 16)
        again = client.post("/api/v1/registry/seed", headers=AUTH).json()
        assert (again["entries_added"], again["entries_kept"]) == (0, 37)
        assert client.get("/api/v1/system/info", headers=AUTH).json()["registry_entries"] == 37
        assert lawphil.requested == []  # loading the list never touches the network
        assert client.post("/api/v1/registry/seed").status_code == 401


def test_loading_names_every_law_and_fills_names_on_entries_loaded_before(settings, lawphil):
    with TestClient(create_app(settings, api_token=TOKEN, scraper=lawphil.scraper())) as client:
        client.post("/api/v1/registry/seed", headers=AUTH)
        rows = client.get("/api/v1/registry", headers=AUTH, params={"limit": 200}).json()["items"]
        assert all(r["short_name"] for r in rows)
        cmta = next(r for r in rows if r["identifier"] == "RA 10863")
        assert (cmta["short_name"], cmta["priority"], cmta["category"]) == (
            "Customs Modernization and Tariff Act (CMTA)", "P0", "core_customs")
        with client.app.state.session_factory.begin() as session:  # an entry loaded before names existed
            session.execute(text("UPDATE law_registry SET short_name = NULL WHERE identifier = 'RA 9280'"))
            session.execute(text("UPDATE law_registry SET short_name = 'My own name' WHERE identifier = 'RA 8424'"))
        client.post("/api/v1/registry/seed", headers=AUTH)
        names = {r["identifier"]: r["short_name"] for r in client.get("/api/v1/registry", headers=AUTH, params={"limit": 200}).json()["items"]}
        assert (names["RA 9280"], names["RA 8424"]) == ("Customs Brokers Act of 2004", "My own name")
