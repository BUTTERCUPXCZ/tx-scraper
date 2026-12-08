"""Response and request models for registry, documents, versions and the dashboard (docs/07). Never ORM rows."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.dto.review import LegalStatusView, ReviewView

# Collection state of a registry entry, derived (docs/08 completeness): the latest version quarantined wins over an
# older current version, so a reviewer sees the newest problem.
COLLECTION_STATES = ("not_collected", "collected", "quarantined", "failed")
# Review of one exact version: no review row = pending (docs/08).
REVIEW_STATUSES = ("pending", "approved", "rejected")


class SourceView(BaseModel):
    key: str
    name: str
    base_url: str
    allowed_hosts: list[str]
    enabled: bool


class RegistryEntryView(BaseModel):
    id: int
    source_key: str
    document_type: str
    identifier: str
    short_name: str | None
    year: int
    category: str
    priority: str
    target_url: str
    fallback_url: str | None = Field(description="E-Library page used only when Lawphil answers not found; Acts only")
    enabled: bool
    collection_state: str
    document_id: int | None
    current_version_id: int | None


class RegistryEntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_type: str
    identifier: str
    year: int
    category: str
    priority: str
    target_url: str
    enabled: bool = True


class RegistryEntryUpdate(BaseModel):
    """docs/07 PATCH: only these fields; identity (type, identifier, year) never changes."""

    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    target_url: str | None = None
    priority: str | None = None
    fallback_url: str | None = None  # null clears it


class RegistryLinkView(BaseModel):
    id: int
    source_identifier: str
    target_identifier: str
    relationship: str
    origin: str
    verified: bool
    reviewer_label: str | None
    reviewed_at: datetime | None


class DocumentView(BaseModel):
    id: int
    registry_id: int
    identifier: str
    short_name: str | None
    document_type: str
    category: str
    priority: str
    title: str | None
    current_version_id: int | None
    source_key: str | None = Field(description="source of the current version, or of the newest if none is current")
    version_count: int
    collection_state: str
    review_status: str = Field(description="of the current version, or of the newest if none is current")


class VersionView(BaseModel):
    id: int
    document_id: int
    is_current: bool
    parser_version: str
    source_key: str = Field(description="site the page came from: lawphil, or elibrary for the fallback")
    source_url: str
    fetched_at: datetime
    issued_date: date | None
    legal_status: str = Field(description="latest reviewer record; unknown when none")
    legal_status_record: LegalStatusView | None
    review_status: str
    review: ReviewView | None
    content_hash: str
    raw_sha256: str
    section_count: int
    failed_checks: list[str]


class SectionView(BaseModel):
    ordinal: int
    block_type: str
    section_label: str | None
    title_path: list[str]
    content: str


class ValidationView(BaseModel):
    check_key: str
    outcome: str
    severity: str
    evidence: dict
    validator_version: str
    checked_at: datetime


class RawPreview(BaseModel):
    """The stored page as plain text, a window at a time; the UI renders it as text, never as HTML (docs/09)."""

    sha256: str
    content_type: str
    byte_size: int
    total_characters: int
    start: int
    text: str


class DashboardSummary(BaseModel):
    registry_total: int
    enabled: int
    by_state: dict[str, int] = Field(description="enabled entries per collection state")
    approved: int = Field(description="enabled entries whose current version is approved")
    by_document_type: dict[str, int] = Field(description="enabled entries per document type")
    active_job_id: int | None
