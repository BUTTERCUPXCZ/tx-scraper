"""Human review of one exact version (docs/08): approve or reject the extraction, record legal status with
evidence, verify amendment links. Approval is fidelity of the stored text, not legal certification."""
from sqlalchemy.orm import Session, sessionmaker

from app.dto.review import LegalStatusRequest, LegalStatusView, ReviewHistory, ReviewRequest, ReviewView, VerifyLinkRequest
from app.exceptions.api import ApiError
from app.models import DocumentReview, DocumentVersion, LegalStatusRecord, RegistryLink
from app.models.base import utc_now
from app.repositories.reviews import ReviewRepository

# Outcomes of a review-severity check that a person must explain before approving (docs/08 manual review).
NEEDS_REASON = ("fail", "warn", "not_checked")


class ReviewService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def review(self, version_id: int, request: ReviewRequest) -> None:
        with self._session_factory.begin() as session:
            _require_version(session, version_id)
            repo = ReviewRepository(session)
            checks = repo.checks(version_id)
            if request.decision == "approved":
                blocking, unresolved = approval_blockers(checks)
                if blocking:
                    raise ApiError(409, "version_quarantined", "a quarantined version cannot be approved; reject it or "
                                   "collect a new version", {"failed_checks": blocking})
                if unresolved and request.reason is None:
                    raise ApiError(400, "reason_required", "explain how these checks were reviewed before approving",
                                   {"checks": unresolved})
            elif request.reason is None:
                raise ApiError(400, "reason_required", "give a reason for rejecting this version")
            repo.add_review(DocumentReview(
                version_id=version_id, decision=request.decision, reviewer_label=request.reviewer_label,
                reason=request.reason, method="single", raw_sha256=repo.raw_sha256(version_id),
            ))

    def record_legal_status(self, version_id: int, request: LegalStatusRequest) -> None:
        with self._session_factory.begin() as session:
            _require_version(session, version_id)
            ReviewRepository(session).add_legal_status(LegalStatusRecord(
                version_id=version_id, status=request.status, evidence=request.evidence,
                evidence_url=request.evidence_url, reviewer_label=request.reviewer_label,
            ))

    def history(self, version_id: int) -> ReviewHistory:
        with self._session_factory() as session:
            _require_version(session, version_id)
            repo = ReviewRepository(session)
            return ReviewHistory(
                reviews=[review_view(r) for r in repo.reviews(version_id)],
                legal_status=[legal_view(r) for r in repo.legal_status_records(version_id)],
            )

    def verify_link(self, link_id: int, request: VerifyLinkRequest) -> None:
        with self._session_factory.begin() as session:
            link = session.get(RegistryLink, link_id)
            if link is None:
                raise ApiError(404, "link_not_found", f"no amendment link {link_id}")
            link.verified, link.reviewer_label, link.reviewed_at = True, request.reviewer_label, utc_now()


def approval_blockers(checks) -> tuple[list[str], list[str]]:
    """(blocking checks that forbid approval, review checks a person must explain), both by key."""
    blocking = sorted(c.check_key for c in checks if c.severity == "quarantine" and c.outcome == "fail")
    unresolved = sorted(c.check_key for c in checks if c.severity == "review" and c.outcome in NEEDS_REASON)
    return blocking, unresolved


def review_view(row: DocumentReview) -> ReviewView:
    return ReviewView(decision=row.decision, reviewer_label=row.reviewer_label, reason=row.reason, reviewed_at=row.reviewed_at,
                      method=row.method, raw_sha256=row.raw_sha256)


def legal_view(row: LegalStatusRecord) -> LegalStatusView:
    return LegalStatusView(status=row.status, evidence=row.evidence, evidence_url=row.evidence_url,
                           reviewer_label=row.reviewer_label, recorded_at=row.recorded_at)


def _require_version(session: Session, version_id: int) -> None:
    if session.get(DocumentVersion, version_id) is None:
        raise ApiError(404, "version_not_found", f"no version {version_id}")
