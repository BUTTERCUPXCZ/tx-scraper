"""Review, legal-status and link-verification requests and views (docs/07, docs/08)."""
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.vocabulary import LEGAL_STATUSES

ReviewerLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


def _https_url(value: str) -> str:
    """Stored as the reviewer's citation; never fetched or opened by the backend."""
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError("evidence URL must be an https URL")
    return value


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    reviewer_label: ReviewerLabel
    reason: Reason | None = None


class BulkScope(BaseModel):
    """Which versions to consider: every document's version awaiting review ("all_passed", across all pages), or the
    versions picked in the table ("selected")."""

    model_config = ConfigDict(extra="forbid")
    scope: Literal["all_passed", "selected"]
    version_ids: Annotated[list[int], Field(max_length=1000)] = []

    @model_validator(mode="after")
    def _ids_match_scope(self) -> "BulkScope":
        if (self.scope == "selected") != bool(self.version_ids):
            raise ValueError("give version_ids with scope 'selected', and only then")
        return self


class BulkReviewRequest(BulkScope):
    reviewer_label: ReviewerLabel


class BulkItem(BaseModel):
    version_id: int
    document_id: int | None
    identifier: str | None
    short_name: str | None
    raw_sha256: str | None  # checksum of the page this version was read from
    reason: Literal["needs_attention", "check_by_eye", "already_reviewed", "not_current"] | None = None
    checks: list[str] = []


class BulkReviewPlan(BaseModel):
    """Eligible: every blocking and review check passed on the newest check run, and nobody has reviewed it yet."""

    eligible: list[BulkItem]
    excluded: list[BulkItem]


class BulkReviewResult(BaseModel):
    approved: list[BulkItem]
    excluded: list[BulkItem]


class LegalStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal[LEGAL_STATUSES]  # type: ignore[valid-type]
    evidence: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=4000)]
    evidence_url: Annotated[str, StringConstraints(max_length=2000), AfterValidator(_https_url)] | None = None
    reviewer_label: ReviewerLabel


class VerifyLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer_label: ReviewerLabel


class ReviewView(BaseModel):
    decision: str
    reviewer_label: str
    reason: str | None
    reviewed_at: datetime
    method: str = "single"  # single | bulk
    raw_sha256: str | None = None  # checksum of the approved page; null for reviews made before it was recorded


class LegalStatusView(BaseModel):
    status: str
    evidence: str
    evidence_url: str | None
    reviewer_label: str
    recorded_at: datetime


class ReviewHistory(BaseModel):
    """Newest first. The first entry of each list is the version's current decision / legal status."""

    reviews: list[ReviewView]
    legal_status: list[LegalStatusView]
