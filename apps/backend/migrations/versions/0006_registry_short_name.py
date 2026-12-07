"""registry short name

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Additive and nullable: existing rows keep everything; the registry seed fills names it knows.
    op.add_column("law_registry", sa.Column("short_name", sa.String(120), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("0006 has no downgrade: restore from backup instead")
