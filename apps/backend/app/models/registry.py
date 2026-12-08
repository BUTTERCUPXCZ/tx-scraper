from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt, UtcDateTime
from app.models.vocabulary import CATEGORIES, DOCUMENT_TYPES, LINK_RELATIONSHIPS, PRIORITIES, one_of


class Source(CreatedAt, Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    base_url: Mapped[str] = mapped_column(Text)
    allowed_hosts_json: Mapped[list[str]] = mapped_column(JSON)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class LawRegistry(CreatedAt, Base):
    """One collection target: an Act or a decision. Identity is jurisdiction + document_type + identifier."""

    __tablename__ = "law_registry"
    __table_args__ = (
        UniqueConstraint("jurisdiction", "document_type", "identifier"),
        CheckConstraint(one_of("document_type", DOCUMENT_TYPES), name="document_type"),
        CheckConstraint(one_of("category", CATEGORIES), name="category"),
        CheckConstraint(one_of("priority", PRIORITIES), name="priority"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    jurisdiction: Mapped[str] = mapped_column(String(8))
    document_type: Mapped[str] = mapped_column(String(32))
    identifier: Mapped[str] = mapped_column(String(64), index=True)
    short_name: Mapped[str | None] = mapped_column(String(120))  # e.g. "Customs Modernization and Tariff Act (CMTA)"
    year: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(32))
    expected_title: Mapped[str | None] = mapped_column(Text)
    target_url: Mapped[str] = mapped_column(Text)
    # E-Library page used only when Lawphil answers not found (docs/SPEC-elibrary-fallback.md); Acts only.
    fallback_url: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(2))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class RegistryLink(CreatedAt, Base):
    """A curated relationship between two registry entries (e.g. RA 10654 amends RA 8550); unverified until reviewed."""

    __tablename__ = "registry_links"
    __table_args__ = (
        UniqueConstraint("source_registry_id", "target_registry_id", "relationship"),
        CheckConstraint(one_of("relationship", LINK_RELATIONSHIPS), name="relationship"),
        CheckConstraint("source_registry_id <> target_registry_id", name="not_self"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_registry_id: Mapped[int] = mapped_column(ForeignKey("law_registry.id", ondelete="RESTRICT"))
    target_registry_id: Mapped[int] = mapped_column(ForeignKey("law_registry.id", ondelete="RESTRICT"))
    relationship: Mapped[str] = mapped_column(String(16))
    origin: Mapped[str] = mapped_column(String(16))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer_label: Mapped[str | None] = mapped_column(String(200))
    reviewed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
