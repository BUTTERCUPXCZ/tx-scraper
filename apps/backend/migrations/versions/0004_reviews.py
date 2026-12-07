"""document reviews and legal status records

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEGAL_STATUSES = ("unknown", "active", "amended", "superseded", "repealed", "suspended", "draft")


def _version_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["version_id"], ["document_versions.id"], name=f"fk_{table}_version_id_document_versions", ondelete="RESTRICT"
    )


def upgrade() -> None:
    op.create_table(
        "document_reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("reviewer_label", sa.String(length=200), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.String(length=40), nullable=False),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name="ck_document_reviews_decision"),
        _version_fk("document_reviews"),
        sa.PrimaryKeyConstraint("id", name="pk_document_reviews"),
    )
    op.create_index("ix_document_reviews_version_id", "document_reviews", ["version_id"])
    op.create_table(
        "legal_status_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("evidence_url", sa.Text(), nullable=True),
        sa.Column("reviewer_label", sa.String(length=200), nullable=False),
        sa.Column("recorded_at", sa.String(length=40), nullable=False),
        sa.CheckConstraint(
            f"status IN ({', '.join(repr(s) for s in LEGAL_STATUSES)})", name="ck_legal_status_records_status"
        ),
        _version_fk("legal_status_records"),
        sa.PrimaryKeyConstraint("id", name="pk_legal_status_records"),
    )
    op.create_index("ix_legal_status_records_version_id", "legal_status_records", ["version_id"])


def downgrade() -> None:
    # Would delete human review decisions; AGENTS.md forbids that without backup and approval.
    raise NotImplementedError("0004 has no downgrade: restore from backup instead")
