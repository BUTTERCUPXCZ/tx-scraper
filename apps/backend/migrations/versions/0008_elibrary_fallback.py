"""E-Library fallback: registry fallback address and version source

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Additive only (docs/SPEC-elibrary-fallback.md). Every version stored so far came from Lawphil, so the default
    # names them correctly without rewriting rows. Plain columns: a CHECK or foreign key would need a rebuild of
    # document_versions, which four tables reference; source keys are validated in code (vocabulary.SOURCE_KEYS).
    op.add_column("law_registry", sa.Column("fallback_url", sa.Text(), nullable=True))
    op.add_column(
        "document_versions", sa.Column("source_key", sa.String(64), nullable=False, server_default="lawphil")
    )


def downgrade() -> None:
    raise NotImplementedError("0008 has no downgrade: restore from backup instead")
