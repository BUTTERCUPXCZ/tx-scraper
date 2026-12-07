"""Bulk approval (docs/08): approve, in one transaction, every version awaiting review whose checks all passed.
Eligibility is decided again inside the write transaction, so a preview is advice and never permission. Approval
is fidelity of the stored text only: it never records legal status, which stays unknown until a reviewer sets it."""
from sqlalchemy.orm import Session, sessionmaker

from app.dto.review import BulkItem, BulkReviewPlan, BulkReviewRequest, BulkReviewResult, BulkScope
from app.models import DocumentReview
from app.models.base import utc_now
from app.repositories.reviews import FocusVersion, ReviewRepository
from app.services.review.reviews import approval_blockers

BULK_REASON = "bulk approval: every automatic check passed"


class BulkReviewService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def preview(self, scope: BulkScope) -> BulkReviewPlan:
        with self._session_factory() as session:
            return _plan(ReviewRepository(session), scope)

    def approve(self, request: BulkReviewRequest) -> BulkReviewResult:
        with self._session_factory.begin() as session:  # BEGIN IMMEDIATE: decide and write under one lock
            repo = ReviewRepository(session)
            plan = _plan(repo, request)
            now = utc_now()
            for item in plan.eligible:
                repo.add_review(DocumentReview(
                    version_id=item.version_id, decision="approved", reviewer_label=request.reviewer_label,
                    reason=BULK_REASON, reviewed_at=now, method="bulk", raw_sha256=item.raw_sha256,
                ))
            return BulkReviewResult(approved=plan.eligible, excluded=plan.excluded)


def _plan(repo: ReviewRepository, scope: BulkScope) -> BulkReviewPlan:
    focus = repo.focus_versions()
    reviews = repo.latest_reviews([f.version_id for f in focus])
    if scope.scope == "all_passed":
        candidates = [f for f in focus if f.version_id not in reviews]  # awaiting review, on every page
        excluded: list[BulkItem] = []
    else:
        by_id = {f.version_id: f for f in focus}
        wanted = list(dict.fromkeys(scope.version_ids))
        candidates = [by_id[v] for v in wanted if v in by_id and v not in reviews]
        excluded = [
            _item(by_id[v], "already_reviewed") if v in by_id
            else BulkItem(version_id=v, document_id=None, identifier=None, short_name=None, raw_sha256=None,
                          reason="not_current")
            for v in wanted if v not in by_id or v in reviews
        ]
    checks = repo.checks_by_version([c.version_id for c in candidates])
    eligible = []
    for candidate in candidates:
        if candidate.version_id not in checks:  # nothing proves it passed
            excluded.append(_item(candidate, "needs_attention", ["no stored checks"]))
            continue
        blocking, unresolved = approval_blockers(checks[candidate.version_id])
        if blocking:
            excluded.append(_item(candidate, "needs_attention", blocking))
        elif unresolved:
            excluded.append(_item(candidate, "check_by_eye", unresolved))
        else:
            eligible.append(_item(candidate))
    return BulkReviewPlan(eligible=eligible, excluded=excluded)


def _item(f: FocusVersion, reason: str | None = None, checks: list[str] | None = None) -> BulkItem:
    return BulkItem(version_id=f.version_id, document_id=f.document_id, identifier=f.identifier,
                    short_name=f.short_name, raw_sha256=f.raw_sha256, reason=reason, checks=checks or [])
