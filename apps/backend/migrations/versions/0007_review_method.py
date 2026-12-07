"""review method and approved page checksum

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-06
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Additive: earlier reviews were all made one at a time, so they read as "single"; their checksum stays unknown.
    op.add_column("document_reviews", sa.Column("method", sa.String(16), nullable=False, server_default="single"))
    op.add_column("document_reviews", sa.Column("raw_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("0007 has no downgrade: restore from backup instead")
