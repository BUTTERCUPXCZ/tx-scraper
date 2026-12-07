"""export history

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "export_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("export_id", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("version_ids", sa.JSON(), nullable=False),
        sa.Column("relative_path", sa.Text(), nullable=True),
        sa.Column("manifest_json", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("completed_at", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.String(length=40), nullable=False),
        sa.CheckConstraint("status IN ('running', 'completed', 'failed')", name="ck_export_history_status"),
        sa.CheckConstraint("format IN ('jsonl', 'json', 'markdown')", name="ck_export_history_format"),
        sa.PrimaryKeyConstraint("id", name="pk_export_history"),
        sa.UniqueConstraint("export_id", name="uq_export_history_export_id"),
    )
    op.create_index("ix_export_history_status", "export_history", ["status"])


def downgrade() -> None:
    # Would drop the record of what was exported; AGENTS.md forbids that without backup and approval.
    raise NotImplementedError("0005 has no downgrade: restore from backup instead")
