from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, UtcDateTime
from app.models.vocabulary import BLOCK_TYPES, CHECK_OUTCOMES, CHECK_SEVERITIES, LEGAL_STATUSES, one_of


class Document(CreatedAt, Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    registry_id: Mapped[int] = mapped_column(ForeignKey("law_registry.id", ondelete="RESTRICT"), unique=True)
    title: Mapped[str | None] = mapped_column(Text)
    # Must belong to this document: enforced by the service in the same transaction (docs/06).
    # use_alter breaks the documents <-> document_versions cycle for SQLAlchemy's table ordering; the schema
    # comes from migration 0001, which declares this FK inline (SQLite cannot add it afterwards).
    current_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="RESTRICT", use_alter=True)
    )


class RawArtifact(CreatedAt, Base):
    """Original page bytes on disk under raw/; immutable."""

    __tablename__ = "raw_artifacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    relative_path: Mapped[str] = mapped_column(Text, unique=True)
    byte_size: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(200))


class DocumentVersion(CreatedAt, Base):
    """One parse of one raw artifact; immutable."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "raw_artifact_id", "parser_version"),
        CheckConstraint(one_of("legal_status", LEGAL_STATUSES), name="legal_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"), index=True)
    raw_artifact_id: Mapped[int] = mapped_column(ForeignKey("raw_artifacts.id", ondelete="RESTRICT"))
    parser_version: Mapped[str] = mapped_column(String(64))
    full_text: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    source_key: Mapped[str] = mapped_column(String(64), default="lawphil", server_default="lawphil")  # SOURCE_KEYS
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime)
    legal_status: Mapped[str] = mapped_column(String(16), default="unknown")
    issued_date: Mapped[date | None] = mapped_column(Date)
    effective_date: Mapped[date | None] = mapped_column(Date)
    content_hash: Mapped[str] = mapped_column(String(64))


class DocumentSection(Base):
    """One ordered block of a version: a section of an Act, or a caption/body/ruling/footnote/opinion of a decision."""

    __tablename__ = "document_sections"
    __table_args__ = (
        UniqueConstraint("version_id", "ordinal"),
        CheckConstraint(one_of("block_type", BLOCK_TYPES), name="block_type"),
        CheckConstraint("ordinal >= 1", name="ordinal_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="RESTRICT"))
    ordinal: Mapped[int] = mapped_column(Integer)
    block_type: Mapped[str] = mapped_column(String(16))
    title_path: Mapped[list[str]] = mapped_column(JSON, default=list)
    section_label: Mapped[str | None] = mapped_column(String(64))
    heading: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    locator_json: Mapped[dict] = mapped_column(JSON, default=dict)


class ValidationResult(Base):
    """One docs/08 check of one version, with its evidence. Append-only. A version is quarantined while it has a
    failed check of severity `quarantine`; that is derived from these rows, never stored twice."""

    __tablename__ = "validation_results"
    __table_args__ = (
        CheckConstraint(one_of("outcome", CHECK_OUTCOMES), name="outcome"),
        CheckConstraint(one_of("severity", CHECK_SEVERITIES), name="severity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="RESTRICT"), index=True)
    check_key: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    outcome: Mapped[str] = mapped_column(String(16))
    evidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    validator_version: Mapped[str] = mapped_column(String(32))
    checked_at: Mapped[datetime] = mapped_column(UtcDateTime)
