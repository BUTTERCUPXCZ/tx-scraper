"""registry and documents

Revision ID: 0001
Revises: 
Create Date: 2026-12-06 21:18:29.813422
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('raw_artifacts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('relative_path', sa.Text(), nullable=False),
    sa.Column('byte_size', sa.Integer(), nullable=False),
    sa.Column('content_type', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_raw_artifacts')),
    sa.UniqueConstraint('relative_path', name=op.f('uq_raw_artifacts_relative_path')),
    sa.UniqueConstraint('sha256', name=op.f('uq_raw_artifacts_sha256'))
    )
    op.create_table('sources',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.String(length=64), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('base_url', sa.Text(), nullable=False),
    sa.Column('allowed_hosts_json', sa.JSON(), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sources')),
    sa.UniqueConstraint('key', name=op.f('uq_sources_key'))
    )
    op.create_table('law_registry',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=False),
    sa.Column('jurisdiction', sa.String(length=8), nullable=False),
    sa.Column('document_type', sa.String(length=32), nullable=False),
    sa.Column('identifier', sa.String(length=64), nullable=False),
    sa.Column('year', sa.Integer(), nullable=False),
    sa.Column('category', sa.String(length=32), nullable=False),
    sa.Column('expected_title', sa.Text(), nullable=True),
    sa.Column('target_url', sa.Text(), nullable=False),
    sa.Column('priority', sa.String(length=2), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.CheckConstraint("category IN ('core_customs', 'trade_taxation', 'agri_import_export', 'regulated_commodities', 'export_ecozones')", name=op.f('ck_law_registry_category')),
    sa.CheckConstraint("document_type IN ('republic_act', 'decision')", name=op.f('ck_law_registry_document_type')),
    sa.CheckConstraint("priority IN ('P0', 'P1', 'P2')", name=op.f('ck_law_registry_priority')),
    sa.ForeignKeyConstraint(['source_id'], ['sources.id'], name=op.f('fk_law_registry_source_id_sources'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_law_registry')),
    sa.UniqueConstraint('jurisdiction', 'document_type', 'identifier', name=op.f('uq_law_registry_jurisdiction_document_type_identifier'))
    )
    with op.batch_alter_table('law_registry', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_law_registry_identifier'), ['identifier'], unique=False)

    op.create_table('documents',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('registry_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('current_version_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.ForeignKeyConstraint(['current_version_id'], ['document_versions.id'], name=op.f('fk_documents_current_version_id_document_versions'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['registry_id'], ['law_registry.id'], name=op.f('fk_documents_registry_id_law_registry'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_documents')),
    sa.UniqueConstraint('registry_id', name=op.f('uq_documents_registry_id'))
    )
    op.create_table('registry_links',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source_registry_id', sa.Integer(), nullable=False),
    sa.Column('target_registry_id', sa.Integer(), nullable=False),
    sa.Column('relationship', sa.String(length=16), nullable=False),
    sa.Column('origin', sa.String(length=16), nullable=False),
    sa.Column('verified', sa.Boolean(), nullable=False),
    sa.Column('reviewer_label', sa.String(length=200), nullable=True),
    sa.Column('reviewed_at', sa.String(length=40), nullable=True),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.CheckConstraint("relationship IN ('amends', 'repeals')", name=op.f('ck_registry_links_relationship')),
    sa.CheckConstraint('source_registry_id <> target_registry_id', name=op.f('ck_registry_links_not_self')),
    sa.ForeignKeyConstraint(['source_registry_id'], ['law_registry.id'], name=op.f('fk_registry_links_source_registry_id_law_registry'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['target_registry_id'], ['law_registry.id'], name=op.f('fk_registry_links_target_registry_id_law_registry'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_registry_links')),
    sa.UniqueConstraint('source_registry_id', 'target_registry_id', 'relationship', name=op.f('uq_registry_links_source_registry_id_target_registry_id_relationship'))
    )
    op.create_table('document_versions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=False),
    sa.Column('raw_artifact_id', sa.Integer(), nullable=False),
    sa.Column('parser_version', sa.String(length=64), nullable=False),
    sa.Column('full_text', sa.Text(), nullable=False),
    sa.Column('source_url', sa.Text(), nullable=False),
    sa.Column('fetched_at', sa.String(length=40), nullable=False),
    sa.Column('legal_status', sa.String(length=16), nullable=False),
    sa.Column('issued_date', sa.Date(), nullable=True),
    sa.Column('effective_date', sa.Date(), nullable=True),
    sa.Column('content_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.String(length=40), nullable=False),
    sa.CheckConstraint("legal_status IN ('unknown', 'active', 'amended', 'superseded', 'repealed', 'suspended', 'draft')", name=op.f('ck_document_versions_legal_status')),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name=op.f('fk_document_versions_document_id_documents'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['raw_artifact_id'], ['raw_artifacts.id'], name=op.f('fk_document_versions_raw_artifact_id_raw_artifacts'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_versions')),
    sa.UniqueConstraint('document_id', 'raw_artifact_id', 'parser_version', name=op.f('uq_document_versions_document_id_raw_artifact_id_parser_version'))
    )
    with op.batch_alter_table('document_versions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_document_versions_document_id'), ['document_id'], unique=False)

    op.create_table('document_sections',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=False),
    sa.Column('ordinal', sa.Integer(), nullable=False),
    sa.Column('block_type', sa.String(length=16), nullable=False),
    sa.Column('title_path', sa.JSON(), nullable=False),
    sa.Column('section_label', sa.String(length=64), nullable=True),
    sa.Column('heading', sa.Text(), nullable=True),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('locator_json', sa.JSON(), nullable=False),
    sa.CheckConstraint("block_type IN ('section', 'annex', 'table', 'caption', 'body', 'ruling', 'footnote', 'opinion')", name=op.f('ck_document_sections_block_type')),
    sa.CheckConstraint('ordinal >= 1', name=op.f('ck_document_sections_ordinal_positive')),
    sa.ForeignKeyConstraint(['version_id'], ['document_versions.id'], name=op.f('fk_document_sections_version_id_document_versions'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_document_sections')),
    sa.UniqueConstraint('version_id', 'ordinal', name=op.f('uq_document_sections_version_id_ordinal'))
    )


def downgrade() -> None:
    # Dropping these tables destroys collected data; AGENTS.md forbids that without backup and explicit approval.
    raise NotImplementedError("0001 has no downgrade: restore from backup instead")
