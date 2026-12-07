"""scraping jobs

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06 21:33:23.085381
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('scraping_jobs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('total', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.String(length=40), nullable=True),
    sa.Column('finished_at', sa.String(length=40), nullable=True),
    sa.Column('cancel_requested', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'partial_failed', 'failed', 'cancelled', 'interrupted')", name=op.f('ck_scraping_jobs_status')),
    sa.CheckConstraint('total >= 1', name=op.f('ck_scraping_jobs_total_positive')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scraping_jobs'))
    )
    with op.batch_alter_table('scraping_jobs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_scraping_jobs_status'), ['status'], unique=False)

    op.create_table('scraping_job_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('job_id', sa.Integer(), nullable=False),
    sa.Column('registry_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('attempt_count', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=True),
    sa.Column('error_code', sa.String(length=64), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('started_at', sa.String(length=40), nullable=True),
    sa.Column('finished_at', sa.String(length=40), nullable=True),
    sa.CheckConstraint("status IN ('queued', 'running', 'collected', 'unchanged', 'quarantined', 'failed', 'cancelled', 'interrupted')", name=op.f('ck_scraping_job_items_status')),
    sa.CheckConstraint('attempt_count >= 0', name=op.f('ck_scraping_job_items_attempt_count_nonnegative')),
    sa.ForeignKeyConstraint(['job_id'], ['scraping_jobs.id'], name=op.f('fk_scraping_job_items_job_id_scraping_jobs'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['registry_id'], ['law_registry.id'], name=op.f('fk_scraping_job_items_registry_id_law_registry'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['version_id'], ['document_versions.id'], name=op.f('fk_scraping_job_items_version_id_document_versions'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scraping_job_items')),
    sa.UniqueConstraint('job_id', 'registry_id', name=op.f('uq_scraping_job_items_job_id_registry_id'))
    )


def downgrade() -> None:
    # Dropping job tables destroys job history; AGENTS.md forbids that without backup and explicit approval.
    raise NotImplementedError("0002 has no downgrade: restore from backup instead")
