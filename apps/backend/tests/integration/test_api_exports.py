"""Exports through the API (docs/10, docs/12 export cases) on versions collected by the API's own runner from saved
pages: RA 10863 and G.R. No. 180046 approved, G.R. No. 148263 pending, G.R. No. 173931 quarantined."""
import hashlib
import json
import time

import pytest
from sqlalchemy import select

from app.models import DocumentSection, ExportRecord, RegistryLink
from tests.integration.test_api_catalog import client, get  # noqa: F401  (fixture and helper)
from tests.integration.test_api_jobs import AUTH

REVIEWER = {"reviewer_label": "M. Santos"}


def version_id(client, identifier):  # noqa: F811
    doc = next(d for d in get(client, "/documents")["items"] if d["identifier"] == identifier)
    return get(client, f"/documents/{doc['id']}/versions")[0]["id"]


@pytest.fixture
def approved(client):  # noqa: F811
    ids = {name: version_id(client, name) for name in ("RA 10863", "G.R. No. 180046", "G.R. No. 148263", "G.R. No. 173931")}
    for name, reason in (("RA 10863", None), ("G.R. No. 180046", "read against the page")):
        response = client.post(f"/api/v1/versions/{ids[name]}/review", headers=AUTH,
                               json=REVIEWER | {"decision": "approved", "reason": reason})
        assert response.status_code == 200, response.text
    return ids


def export(client, version_ids, fmt):  # noqa: F811
    response = client.post("/api/v1/exports", headers=AUTH, json={"version_ids": version_ids, "format": fmt})
    assert response.status_code == 202, response.text
    export_id = response.json()["export_id"]
    for _ in range(200):
        view = get(client, f"/exports/{export_id}")
        if view["status"] != "running":
            return view
        time.sleep(0.02)
    raise AssertionError("export still running")


def stored_sections(session_factory, version):
    with session_factory() as session:
        return [(s.ordinal, s.content) for s in session.scalars(
            select(DocumentSection).where(DocumentSection.version_id == version).order_by(DocumentSection.ordinal))]


def check_manifest(settings, view):
    directory = settings.data_dir / view["relative_path"]
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest == view["manifest"]
    on_disk = sorted(str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file())
    assert on_disk == sorted([f["name"] for f in manifest["files"]] + ["manifest.json"])
    for f in manifest["files"]:
        data = (directory / f["name"]).read_bytes()
        assert (len(data), hashlib.sha256(data).hexdigest()) == (f["bytes"], f["sha256"]), f["name"]
    return directory, manifest


@pytest.mark.parametrize("fmt, name", [("jsonl", "records.jsonl"), ("json", "records.json")])
def test_record_exports_hold_the_exact_stored_text_in_order(client, approved, settings, session_factory, fmt, name):  # noqa: F811
    view = export(client, [approved["RA 10863"], approved["G.R. No. 180046"]], fmt)
    assert view["status"] == "completed", view["error"]
    directory, manifest = check_manifest(settings, view)
    text = (directory / name).read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines()] if fmt == "jsonl" else json.loads(text)

    # decision sorts before republic_act; within a document, by ordinal
    order = [(r["document_type"], r["version_id"]) for r in rows]
    assert order == sorted(order, key=lambda o: o[0]) and order[0][0] == "decision"
    for identifier in ("G.R. No. 180046", "RA 10863"):
        vid = approved[identifier]
        mine = [(r["ordinal"], r["content"]) for r in rows if r["version_id"] == str(vid)]
        assert mine == stored_sections(session_factory, vid), identifier
    first = rows[0]
    assert {"schema_version", "document_id", "version_id", "block_type", "section_label", "ordinal", "heading",
            "content", "source_url", "raw_sha256", "fetched_at", "effective_date", "legal_status", "quality_status",
            "review_status", "title_path", "parser_version", "reviewer_label"} <= set(first)
    assert (first["schema_version"], first["review_status"], first["legal_status"]) == ("1.2", "approved", "unknown")
    assert {r["source_key"] for r in rows} == {"lawphil"} and manifest["sources"] == ["lawphil"]
    assert len(first["raw_sha256"]) == 64 and first["fetched_at"]
    assert manifest["record_counts"] == {"documents": 2, "records": len(rows), "links": 0}
    assert manifest["version_ids"] == [approved["G.R. No. 180046"], approved["RA 10863"]]
    assert "not a legal certification" in manifest["legal_status_warning"]
    decision = manifest["documents"][0]
    assert (decision["decision_kind"], decision["ponente"], decision["review_reason"]) == ("decision", None, "read against the page")
    assert set(decision["checks_needing_review"]) >= {"coverage", "fidelity"}


def test_markdown_export_has_one_file_per_version_with_every_block(client, approved, settings, session_factory):  # noqa: F811
    view = export(client, [approved["RA 10863"]], "markdown")
    directory, manifest = check_manifest(settings, view)
    name = f"markdown/ra-10863-v{approved['RA 10863']}.md"
    assert [f["name"] for f in manifest["files"]] == ["links.json", name]
    text = (directory / name).read_text(encoding="utf-8")
    assert text.startswith("# RA 10863\n") and "not a legal certification" in text
    position = 0
    for ordinal, content in stored_sections(session_factory, approved["RA 10863"]):
        position = text.index(content, position)  # every block's exact text, in order


@pytest.mark.parametrize("name, reason", [
    ("G.R. No. 148263", "not_approved"), ("G.R. No. 173931", "quarantined"),
])
def test_unapproved_or_quarantined_versions_are_refused(client, approved, name, reason):  # noqa: F811
    response = client.post("/api/v1/exports", headers=AUTH,
                           json={"version_ids": [approved["RA 10863"], approved[name], 999], "format": "json"})
    assert response.status_code == 409
    assert response.json()["details"]["versions"] == [
        {"version_id": approved[name], "reason": reason}, {"version_id": 999, "reason": "not_found"},
    ]
    assert get(client, "/exports")["total"] == 0


def test_a_rejected_version_is_refused_even_if_approved_before(client, approved):  # noqa: F811
    client.post(f"/api/v1/versions/{approved['RA 10863']}/review", headers=AUTH,
                json=REVIEWER | {"decision": "rejected", "reason": "Section 3 cut"})
    response = client.post("/api/v1/exports", headers=AUTH, json={"version_ids": [approved["RA 10863"]], "format": "json"})
    assert response.json()["details"]["versions"] == [{"version_id": approved["RA 10863"], "reason": "not_approved"}]


def test_links_between_exported_documents_carry_their_verified_flag(client, approved, decisions, session_factory, settings):  # noqa: F811
    with session_factory.begin() as session:
        session.add_all([
            RegistryLink(source_registry_id=decisions["RA 10863"], target_registry_id=decisions["G.R. No. 180046"],
                         relationship="amends", origin="seed"),
            RegistryLink(source_registry_id=decisions["RA 10863"], target_registry_id=decisions["G.R. No. 148263"],
                         relationship="repeals", origin="seed"),  # 148263 not exported: left out
        ])
    view = export(client, [approved["RA 10863"], approved["G.R. No. 180046"]], "jsonl")
    links = json.loads((settings.data_dir / view["relative_path"] / "links.json").read_text(encoding="utf-8"))
    assert [(l["source"], l["relationship"], l["target"], l["verified"], l["status"]) for l in links] == [
        ("RA 10863", "amends", "G.R. No. 180046", False, "unverified"),
    ]
    assert view["manifest"]["record_counts"]["links"] == 1


def test_recorded_legal_status_and_its_evidence_are_exported(client, approved):  # noqa: F811
    client.post(f"/api/v1/versions/{approved['RA 10863']}/legal-status", headers=AUTH,
                json=REVIEWER | {"status": "amended", "evidence": "Section 800 amended by RA 12345"})
    view = export(client, [approved["RA 10863"]], "json")
    document = view["manifest"]["documents"][0]
    assert (document["legal_status"], document["legal_status_evidence"]) == ("amended", "Section 800 amended by RA 12345")


def test_a_review_changed_after_start_fails_the_export_without_files(client, approved, settings):  # noqa: F811
    service = client.app.state.exports
    export_id = service.start([approved["RA 10863"]], "json")
    client.post(f"/api/v1/versions/{approved['RA 10863']}/review", headers=AUTH,
                json=REVIEWER | {"decision": "rejected", "reason": "found a gap"})
    service.run(export_id)
    view = get(client, f"/exports/{export_id}")
    assert view["status"] == "failed" and "selection changed" in view["error"]
    assert not settings.exports_dir.exists() or not any(settings.exports_dir.iterdir())


def test_a_crash_while_writing_leaves_no_partial_export(client, approved, settings, monkeypatch):  # noqa: F811
    seen = []

    def explode(directory, *args):
        # Observed here, asserted below: the service's error handling would swallow an assertion raised in here.
        seen.append((directory.name, sorted(p.name for p in directory.parent.iterdir())))
        (directory / "records.json").write_text("half")
        raise OSError("disk full")

    monkeypatch.setattr("app.services.export.exports.write_export", explode)
    view = export(client, [approved["RA 10863"]], "json")
    [(name, present)] = seen
    assert name.startswith(".tmp-") and present == [name]  # written aside; never under its final name while incomplete
    assert (view["status"], view["error"], view["relative_path"]) == ("failed", "unexpected error while writing; see the backend log", None)
    assert not any(settings.exports_dir.iterdir())


def test_one_export_at_a_time_and_startup_recovery(client, approved, settings, session_factory):  # noqa: F811
    with session_factory.begin() as session:
        session.add(ExportRecord(export_id="a" * 32, status="running", format="json", version_ids=[1]))
    busy = client.post("/api/v1/exports", headers=AUTH, json={"version_ids": [approved["RA 10863"]], "format": "json"})
    assert (busy.status_code, busy.json()["code"]) == (409, "export_active")

    for leftover in (settings.exports_dir / f".tmp-{'a' * 32}", settings.exports_dir / ("a" * 32)):
        leftover.mkdir(parents=True)
        (leftover / "records.json").write_text("partial")
    keep = settings.exports_dir / ("b" * 32)  # a finished export's folder is never touched
    keep.mkdir()
    assert client.app.state.exports.recover() == 1
    assert get(client, f"/exports/{'a' * 32}")["status"] == "failed"
    assert sorted(p.name for p in settings.exports_dir.iterdir()) == ["b" * 32]


@pytest.mark.parametrize("body", [
    {"version_ids": [], "format": "json"}, {"version_ids": [1], "format": "csv"},
    {"version_ids": [1], "format": "json", "path": "/tmp/x"}, {"version_ids": list(range(501)), "format": "json"},
])
def test_export_requests_are_validated(client, body):  # noqa: F811
    assert client.post("/api/v1/exports", headers=AUTH, json=body).status_code == 422


def test_export_lookup(client):  # noqa: F811
    assert client.get(f"/api/v1/exports/{'c' * 32}", headers=AUTH).json()["code"] == "export_not_found"
    assert client.get("/api/v1/exports/..%2F..%2Fetc", headers=AUTH).status_code in (404, 422)
    assert client.get("/api/v1/exports/ABC", headers=AUTH).status_code == 422
