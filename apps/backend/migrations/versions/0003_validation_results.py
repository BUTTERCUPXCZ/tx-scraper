"""validation results; heading and attestation block types

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BLOCK_TYPES = (
    "section", "annex", "table", "caption", "body", "ruling", "footnote", "opinion", "heading", "attestation",
)


def _document_sections() -> sa.Table:
    """document_sections as 0001 created it, with the wider block_type CHECK. SQLite cannot alter a CHECK, so
    batch mode rebuilds the table from this definition and copies every row (nothing references this table)."""
    return sa.Table(
        "document_sections",
        sa.MetaData(),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("block_type", sa.String(length=16), nullable=False),
        sa.Column("title_path", sa.JSON(), nullable=False),
        sa.Column("section_label", sa.String(length=64), nullable=True),
        sa.Column("heading", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("locator_json", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            f"block_type IN ({', '.join(repr(v) for v in BLOCK_TYPES)})", name="ck_document_sections_block_type"
        ),
        sa.CheckConstraint("ordinal >= 1", name="ck_document_sections_ordinal_positive"),
        sa.ForeignKeyConstraint(
            ["version_id"], ["document_versions.id"],
            name="fk_document_sections_version_id_document_versions", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_document_sections"),
        sa.UniqueConstraint("version_id", "ordinal", name="uq_document_sections_version_id_ordinal"),
    )


def upgrade() -> None:
    op.create_table(
        "validation_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("check_key", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("validator_version", sa.String(length=32), nullable=False),
        sa.Column("checked_at", sa.String(length=40), nullable=False),
        sa.CheckConstraint("outcome IN ('pass', 'fail', 'warn', 'not_checked')", name="ck_validation_results_outcome"),
        sa.CheckConstraint("severity IN ('quarantine', 'review')", name="ck_validation_results_severity"),
        sa.ForeignKeyConstraint(
            ["version_id"], ["document_versions.id"],
            name="fk_validation_results_version_id_document_versions", ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_validation_results"),
    )
    op.create_index("ix_validation_results_version_id", "validation_results", ["version_id"])
    with op.batch_alter_table("document_sections", copy_from=_document_sections(), recreate="always"):
        pass


def downgrade() -> None:
    # Would drop check evidence and Act blocks of the new types; AGENTS.md forbids that without backup and approval.
    raise NotImplementedError("0003 has no downgrade: restore from backup instead")
