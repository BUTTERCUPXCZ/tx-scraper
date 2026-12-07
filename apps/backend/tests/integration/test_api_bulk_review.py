"""Bulk approval through the API (docs/08): only versions whose every check passed, decided again on write, one
transaction, recorded as method "bulk" with the page checksum; legal status untouched."""
from app.models import DocumentReview
from tests.integration.test_api_catalog import client, get  # noqa: F401  (fixture and helper)
from tests.integration.test_api_jobs import AUTH

REVIEWER = {"reviewer_label": "M. Santos"}


def post(client, path, body):  # noqa: F811
    return client.post(f"/api/v1{path}", headers=AUTH, json=body)


def reasons(items):
    return {i["identifier"]: i["reason"] for i in items}


def test_approve_all_passed_approves_only_clean_versions_across_all_pages(client):  # noqa: F811
    plan = post(client, "/reviews/bulk/preview", {"scope": "all_passed"}).json()
    assert [i["identifier"] for i in plan["eligible"]] == ["RA 10863"]
    excluded = reasons(plan["excluded"])
    assert excluded.pop("G.R. No. 173931") == "needs_attention"  # quarantined: kept for investigation
    assert excluded and set(excluded.values()) == {"check_by_eye"}  # decisions: some checks not automatic

    result = post(client, "/reviews/bulk", {"scope": "all_passed"} | REVIEWER)
    assert result.status_code == 200, result.text
    assert [i["identifier"] for i in result.json()["approved"]] == ["RA 10863"]
    version = next(v for v in get(client, "/documents/" + str(plan["eligible"][0]["document_id"]) + "/versions"))
    review = version["review"]
    assert (version["review_status"], review["method"], review["raw_sha256"]) == ("approved", "bulk", version["raw_sha256"])
    assert review["reviewer_label"] == "M. Santos" and review["reviewed_at"]
    assert (version["legal_status"], version["legal_status_record"]) == ("unknown", None)  # never legally verified
    assert get(client, "/dashboard/summary")["approved"] == 1
    assert post(client, "/reviews/bulk/preview", {"scope": "all_passed"}).json()["eligible"] == []  # nothing left


def test_selected_versions_are_checked_one_by_one(client):  # noqa: F811
    documents = {d["identifier"]: d for d in get(client, "/documents")["items"]}
    clean = documents["RA 10863"]["current_version_id"]
    quarantined = next(v["id"] for v in get(client, f"/documents/{documents['G.R. No. 173931']['id']}/versions"))
    post(client, f"/versions/{clean}/review", {"decision": "approved"} | REVIEWER)

    result = post(client, "/reviews/bulk", {"scope": "selected", "version_ids": [clean, quarantined, 999999]} | REVIEWER)
    body = result.json()
    assert body["approved"] == []
    assert {i["version_id"]: i["reason"] for i in body["excluded"]} == {
        clean: "already_reviewed", quarantined: "needs_attention", 999999: "not_current",
    }
    with client.app.state.session_factory() as session:  # the earlier single approval is the only review
        assert [r.method for r in session.query(DocumentReview)] == ["single"]


def test_approval_decides_again_instead_of_trusting_the_preview(client):  # noqa: F811
    plan = post(client, "/reviews/bulk/preview", {"scope": "all_passed"}).json()
    version_id = plan["eligible"][0]["version_id"]
    post(client, f"/versions/{version_id}/review", {"decision": "rejected", "reason": "wrong page"} | REVIEWER)
    result = post(client, "/reviews/bulk", {"scope": "all_passed"} | REVIEWER).json()
    assert result["approved"] == []
    assert get(client, "/dashboard/summary")["approved"] == 0


def test_bad_requests_are_refused(client):  # noqa: F811
    assert post(client, "/reviews/bulk", {"scope": "selected"} | REVIEWER).status_code == 422
    assert post(client, "/reviews/bulk", {"scope": "all_passed", "version_ids": [1]} | REVIEWER).status_code == 422
    assert post(client, "/reviews/bulk", {"scope": "all_passed"}).status_code == 422  # reviewer name required
    assert client.post("/api/v1/reviews/bulk", json={"scope": "all_passed"} | REVIEWER).status_code == 401
