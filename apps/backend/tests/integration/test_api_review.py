"""Review, legal status and link verification through the API (docs/08, docs/12 review cases), on versions collected
by the API's own runner from saved pages: three decisions (G.R. No. 173931 quarantined) and RA 10863."""
import pytest

from app.models import RegistryLink
from tests.integration.conftest import ACT_FIXTURES
from tests.integration.test_api_catalog import client, get  # noqa: F401  (fixture and helper)
from tests.integration.test_api_jobs import AUTH, wait_terminal

REVIEWER = {"reviewer_label": "M. Santos"}


def version_of(client, identifier):  # noqa: F811
    doc = next(d for d in get(client, "/documents")["items"] if d["identifier"] == identifier)
    return doc, get(client, f"/documents/{doc['id']}/versions")[0]


def review(client, version_id, **body):  # noqa: F811
    return client.post(f"/api/v1/versions/{version_id}/review", headers=AUTH, json=REVIEWER | body)


def test_approving_a_clean_act_marks_that_version_and_document_approved(client):  # noqa: F811
    doc, version = version_of(client, "RA 10863")
    assert (version["review_status"], version["review"], doc["review_status"]) == ("pending", None, "pending")
    approved = review(client, version["id"], decision="approved")
    assert approved.status_code == 200, approved.text
    assert approved.json()["review"] | {"reviewed_at": None} == {
        "decision": "approved", "reviewer_label": "M. Santos", "reason": None, "reviewed_at": None,
        "method": "single", "raw_sha256": version["raw_sha256"],  # the exact page that was approved
    }
    assert get(client, f"/documents/{doc['id']}")["review_status"] == "approved"
    assert [d["identifier"] for d in get(client, "/documents", review_status="approved")["items"]] == ["RA 10863"]
    assert "RA 10863" not in {d["identifier"] for d in get(client, "/documents", review_status="pending")["items"]}
    assert get(client, "/dashboard/summary")["approved"] == 1


def test_a_quarantined_version_cannot_be_approved_but_can_be_rejected_with_a_reason(client):  # noqa: F811
    _, version = version_of(client, "G.R. No. 173931")
    refused = review(client, version["id"], decision="approved", reason="looks fine")
    assert refused.status_code == 409
    assert (refused.json()["code"], refused.json()["details"]) == ("version_quarantined", {"failed_checks": ["identity"]})
    assert review(client, version["id"], decision="rejected").json()["code"] == "reason_required"
    rejected = review(client, version["id"], decision="rejected", reason="page is G.R. No. 180046, not 173931")
    assert rejected.json()["review_status"] == "rejected"
    assert [d["identifier"] for d in get(client, "/documents", review_status="rejected")["items"]] == ["G.R. No. 173931"]


def test_approving_over_unchecked_review_checks_needs_a_reason(client):  # noqa: F811
    _, version = version_of(client, "G.R. No. 148263")
    missing = review(client, version["id"], decision="approved")
    assert (missing.status_code, missing.json()["code"]) == (400, "reason_required")
    assert {"coverage", "fidelity"} <= set(missing.json()["details"]["checks"])
    ok = review(client, version["id"], decision="approved", reason="read against the page: all parts present")
    assert ok.json()["review"]["reason"] == "read against the page: all parts present"


def test_the_latest_review_wins_and_history_is_kept(client):  # noqa: F811
    _, version = version_of(client, "RA 10863")
    review(client, version["id"], decision="approved")
    review(client, version["id"], decision="rejected", reason="Section 1800 text cut short")
    assert get(client, f"/versions/{version['id']}")["review_status"] == "rejected"
    history = get(client, f"/versions/{version['id']}/reviews")
    assert [r["decision"] for r in history["reviews"]] == ["rejected", "approved"]
    assert get(client, "/dashboard/summary")["approved"] == 0
    assert history["legal_status"] == []


def test_a_new_version_starts_pending_and_the_old_approval_stays_on_the_old_version(
    client, decisions, monkeypatch, tmp_path,  # noqa: F811
):
    doc, first = version_of(client, "RA 10863")
    review(client, first["id"], decision="approved")
    page = (ACT_FIXTURES / "ra_10863_2016.html").read_bytes()
    changed = page.replace(b"Customs Modernization and Tariff Act", b"Customs Modernisation and Tariff Act", 1)
    assert changed != page
    (tmp_path / "ra_10863_2016.html").write_bytes(changed)  # the fake serves Act pages from this folder now
    monkeypatch.setattr("tests.integration.conftest.ACT_FIXTURES", tmp_path)
    job = client.post("/api/v1/scraping/jobs", headers=AUTH, json={"registry_ids": [decisions["RA 10863"]]}).json()
    assert wait_terminal(client, job["job_id"])["status"] == "completed"

    newest, older = get(client, f"/documents/{doc['id']}/versions")
    assert (older["id"], older["review_status"], older["is_current"]) == (first["id"], "approved", False)
    assert (newest["review_status"], newest["is_current"]) == ("pending", True)
    assert get(client, f"/documents/{doc['id']}")["review_status"] == "pending"
    assert get(client, "/dashboard/summary")["approved"] == 0


def test_legal_status_is_unknown_until_recorded_with_evidence(client):  # noqa: F811
    _, version = version_of(client, "RA 10863")
    assert (version["legal_status"], version["legal_status_record"]) == ("unknown", None)
    body = REVIEWER | {"status": "amended", "evidence": "Section 800 amended by RA 12345 (2025)",
                       "evidence_url": "https://www.officialgazette.gov.ph/2025/01/01/republic-act-no-12345/"}
    recorded = client.post(f"/api/v1/versions/{version['id']}/legal-status", headers=AUTH, json=body)
    assert recorded.status_code == 200, recorded.text
    assert recorded.json()["legal_status"] == "amended"
    assert recorded.json()["legal_status_record"]["evidence_url"] == body["evidence_url"]
    assert recorded.json()["review_status"] == "pending"  # legal status and review are independent
    assert get(client, f"/versions/{version['id']}/reviews")["legal_status"][0]["evidence"] == body["evidence"]


@pytest.mark.parametrize("change", [
    {"status": "valid"}, {"evidence": "too short"}, {"evidence_url": "http://example.com/x"},
    {"evidence_url": "javascript:alert(1)"}, {"reviewer_label": "   "}, {"extra": 1},
])
def test_legal_status_input_is_validated(client, change):  # noqa: F811
    _, version = version_of(client, "RA 10863")
    body = REVIEWER | {"status": "repealed", "evidence": "Repealed by RA 99999 section 2"} | change
    response = client.post(f"/api/v1/versions/{version['id']}/legal-status", headers=AUTH, json=body)
    assert response.status_code == 422, change


@pytest.mark.parametrize("path, body", [
    ("/versions/999/review", REVIEWER | {"decision": "approved"}),
    ("/versions/999/legal-status", REVIEWER | {"status": "active", "evidence": "In force per the Official Gazette"}),
    ("/registry/links/999/verify", REVIEWER),
])
def test_unknown_targets_are_404(client, path, body):  # noqa: F811
    assert client.post(f"/api/v1{path}", headers=AUTH, json=body).status_code == 404


def test_review_input_is_validated(client):  # noqa: F811
    _, version = version_of(client, "RA 10863")
    for body in ({"decision": "certified"}, {"decision": "approved", "reviewer_label": ""}, {"decision": "approved", "reason": "  "}):
        assert review(client, version["id"], **body).status_code == 422, body


def test_verifying_an_amendment_link(client, decisions, session_factory):  # noqa: F811
    with session_factory.begin() as session:
        link = RegistryLink(source_registry_id=decisions["RA 10863"], target_registry_id=decisions["G.R. No. 148263"],
                            relationship="amends", origin="seed")
        session.add(link)
        session.flush()
        link_id = link.id
    assert get(client, "/registry/links")[0]["verified"] is False
    verified = client.post(f"/api/v1/registry/links/{link_id}/verify", headers=AUTH, json=REVIEWER)
    assert verified.status_code == 200
    assert (verified.json()["verified"], verified.json()["reviewer_label"]) == (True, "M. Santos")
    assert verified.json()["reviewed_at"] is not None
