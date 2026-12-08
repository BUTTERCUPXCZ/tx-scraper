from datetime import datetime

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, StatementError

from app.config.settings import ConfigurationError, load_settings
from alembic import command
from alembic.config import Config

from app.infrastructure.database.engine import create_sqlite_engine
from app.infrastructure.database.migrations import ALEMBIC_INI, upgrade_to_head
from app.models import Base, LawRegistry, Source

TABLES = {
    "sources", "law_registry", "registry_links", "documents",
    "raw_artifacts", "document_versions", "document_sections",
    "scraping_jobs", "scraping_job_items", "validation_results", "document_reviews", "legal_status_records", "export_history",
}


def test_upgrade_creates_milestone_tables(engine):
    assert TABLES <= set(inspect(engine).get_table_names())


def test_migrated_schema_matches_models(engine):
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


def test_upgrade_is_repeatable(engine):
    upgrade_to_head(engine)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0008"


def test_every_connection_gets_the_required_pragmas(engine):
    for _ in range(2):  # a second pooled/new connection too
        with engine.connect() as connection:
            assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
            assert connection.execute(text("PRAGMA journal_mode")).scalar_one() == "wal"
            assert connection.execute(text("PRAGMA busy_timeout")).scalar_one() == 5000
            assert connection.execute(text("PRAGMA synchronous")).scalar_one() == 1  # NORMAL


def test_current_version_foreign_key_exists(engine):
    with engine.connect() as connection:
        targets = {row[2] for row in connection.execute(text("PRAGMA foreign_key_list(documents)"))}
    assert {"law_registry", "document_versions"} <= targets


def _source(session) -> Source:
    source = Source(key="lawphil", name="Lawphil", base_url="https://lawphil.net", allowed_hosts_json=["lawphil.net"])
    session.add(source)
    session.flush()
    return source


def _entry(source_id: int, **overrides) -> LawRegistry:
    values = dict(
        source_id=source_id, jurisdiction="PH", document_type="republic_act", identifier="RA 10863", year=2016,
        category="core_customs", target_url="https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html",
        priority="P0",
    )
    return LawRegistry(**(values | overrides))


def test_foreign_keys_are_enforced(session_factory):
    with session_factory() as session:
        session.add(_entry(source_id=999))
        with pytest.raises(IntegrityError):
            session.flush()


@pytest.mark.parametrize(
    "overrides", [{"category": "tax"}, {"priority": "P9"}, {"document_type": "ordinance"}]
)
def test_closed_vocabularies_are_enforced(session_factory, overrides):
    with session_factory() as session:
        source = _source(session)
        session.add(_entry(source.id, **overrides))
        with pytest.raises(IntegrityError):
            session.flush()


def test_registry_identity_is_unique(session_factory):
    with session_factory() as session:
        source = _source(session)
        session.add_all([_entry(source.id), _entry(source.id, target_url="https://lawphil.net/statutes/repacts/x.html")])
        with pytest.raises(IntegrityError):
            session.flush()


def test_restrict_blocks_deleting_a_referenced_source(session_factory):
    with session_factory() as session:
        source = _source(session)
        session.add(_entry(source.id))
        session.commit()
        with pytest.raises(IntegrityError):
            session.execute(text("DELETE FROM sources"))


def test_naive_timestamps_are_refused(session_factory):
    with session_factory() as session:
        source = Source(key="x", name="x", base_url="https://lawphil.net", allowed_hosts_json=[], created_at=datetime(2026, 1, 1))
        session.add(source)
        with pytest.raises(StatementError):
            session.flush()


def test_timestamps_round_trip_as_utc(session_factory):
    with session_factory() as session:
        source = _source(session)
        session.commit()
        source_id = source.id
    with session_factory() as session:
        stored = session.get(Source, source_id).created_at
    assert stored.utcoffset().total_seconds() == 0


@pytest.mark.parametrize("env", [{}, {"TXDS_DATA_DIR": "  "}, {"TXDS_DATA_DIR": "relative/dir"}])
def test_data_dir_must_be_explicit_and_absolute(env):
    with pytest.raises(ConfigurationError):
        load_settings(env)


def test_data_dir_paths(tmp_path):
    settings = load_settings({"TXDS_DATA_DIR": str(tmp_path)})
    assert settings.database_path == tmp_path / "database" / "tx_datasets.db"
    assert settings.raw_dir == tmp_path / "raw"


def test_upgrade_from_0001_keeps_existing_registry_rows(settings):
    """docs/12: migration smoke test on an existing database, not only an empty one."""
    engine = create_sqlite_engine(settings.database_path)
    config = Config(str(ALEMBIC_INI))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0001")
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO sources (key, name, base_url, allowed_hosts_json, enabled, created_at) "
            "VALUES ('lawphil', 'Lawphil', 'https://lawphil.net', '[\"lawphil.net\"]', 1, '2026-12-06T00:00:00+00:00')"
        ))

    upgrade_to_head(engine)

    with engine.connect() as connection:
        assert connection.execute(text("SELECT key FROM sources")).scalar_one() == "lawphil"
        assert "scraping_jobs" in inspect(connection).get_table_names()
    engine.dispose()


def test_every_transaction_takes_the_write_lock_up_front(engine):
    """BEGIN IMMEDIATE: even a read-only transaction holds the write lock, so a second writer waits at BEGIN
    (bounded by busy_timeout) instead of failing halfway through its own transaction."""
    import sqlite3

    with engine.connect() as first:
        first.execute(text("SELECT 1"))  # autobegin through our engine
        other = engine.raw_connection()
        try:
            other.driver_connection.execute("PRAGMA busy_timeout=100")
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.driver_connection.execute("BEGIN IMMEDIATE")
        finally:
            other.close()
        first.rollback()


def test_upgrade_from_0002_keeps_sections_and_allows_the_new_block_types(settings):
    """0003 rebuilds document_sections to widen its CHECK: existing rows must survive, constraints must stay."""
    engine = create_sqlite_engine(settings.database_path)
    config = Config(str(ALEMBIC_INI))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0002")
    now = "'2026-12-06T00:00:00+00:00'"
    with engine.begin() as c:
        for sql in (
            f"INSERT INTO sources (id, key, name, base_url, allowed_hosts_json, enabled, created_at) VALUES (1, 'lawphil', 'L', 'https://lawphil.net', '[]', 1, {now})",
            f"INSERT INTO law_registry (id, source_id, jurisdiction, document_type, identifier, year, category, target_url, priority, enabled, created_at) VALUES (1, 1, 'PH', 'decision', 'G.R. No. 1', 2009, 'core_customs', 'https://lawphil.net/judjuris/x.html', 'P1', 1, {now})",
            f"INSERT INTO documents (id, registry_id, title, created_at) VALUES (1, 1, 't', {now})",
            f"INSERT INTO raw_artifacts (id, sha256, relative_path, byte_size, content_type, created_at) VALUES (1, 'a', 'a', 1, 'text/html', {now})",
            f"INSERT INTO document_versions (id, document_id, raw_artifact_id, parser_version, full_text, source_url, fetched_at, legal_status, content_hash, created_at) VALUES (1, 1, 1, 'p', 'x', 'u', {now}, 'unknown', 'h', {now})",
            "INSERT INTO document_sections (version_id, ordinal, block_type, title_path, content, locator_json) VALUES (1, 1, 'body', '[]', 'kept text', '{}')",
        ):
            c.execute(text(sql))

    upgrade_to_head(engine)

    insert = "INSERT INTO document_sections (version_id, ordinal, block_type, title_path, content, locator_json) VALUES (1, :o, :t, '[]', 'x', '{}')"
    with engine.begin() as c:
        assert c.execute(text("SELECT content FROM document_sections")).scalar_one() == "kept text"
        c.execute(text(insert), {"o": 2, "t": "heading"})
        c.execute(text(insert), {"o": 3, "t": "attestation"})
    for ordinal, block_type in ((4, "nonsense"), (1, "body")):  # CHECK and unique (version, ordinal) still enforced
        with pytest.raises(Exception):
            with engine.begin() as c:
                c.execute(text(insert), {"o": ordinal, "t": block_type})
    with pytest.raises(Exception):  # foreign key still enforced
        with engine.begin() as c:
            c.execute(text("INSERT INTO document_sections (version_id, ordinal, block_type, title_path, content, locator_json) VALUES (99, 1, 'body', '[]', 'x', '{}')"))
    engine.dispose()


def test_upgrade_from_0007_marks_existing_versions_as_lawphil_and_keeps_every_row(settings):
    """0008 (E-Library fallback): additive columns; a populated database keeps its rows, existing versions read
    source_key = lawphil and registry entries have no fallback address."""
    engine = create_sqlite_engine(settings.database_path)
    config = Config(str(ALEMBIC_INI))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0007")
    now = "'2026-12-06T00:00:00+00:00'"
    with engine.begin() as c:
        for sql in (
            f"INSERT INTO sources (id, key, name, base_url, allowed_hosts_json, enabled, created_at) VALUES (1, 'lawphil', 'L', 'https://lawphil.net', '[]', 1, {now})",
            f"INSERT INTO law_registry (id, source_id, jurisdiction, document_type, identifier, year, category, target_url, priority, enabled, created_at) VALUES (1, 1, 'PH', 'republic_act', 'RA 10863', 2016, 'core_customs', 'https://lawphil.net/statutes/repacts/ra2016/ra_10863_2016.html', 'P0', 1, {now})",
            f"INSERT INTO documents (id, registry_id, title, created_at) VALUES (1, 1, 't', {now})",
            f"INSERT INTO raw_artifacts (id, sha256, relative_path, byte_size, content_type, created_at) VALUES (1, 'a', 'a', 1, 'text/html', {now})",
            f"INSERT INTO document_versions (id, document_id, raw_artifact_id, parser_version, full_text, source_url, fetched_at, legal_status, content_hash, created_at) VALUES (1, 1, 1, 'lawphil-statute/2', 'kept text', 'u', {now}, 'unknown', 'h', {now})",
        ):
            c.execute(text(sql))

    upgrade_to_head(engine)

    with engine.begin() as c:
        assert c.execute(text("SELECT full_text, source_key FROM document_versions")).one() == ("kept text", "lawphil")
        assert c.execute(text("SELECT identifier, fallback_url FROM law_registry")).one() == ("RA 10863", None)
        # a version written without naming its source is a Lawphil version, as every version was before 0008
        c.execute(text(
            f"INSERT INTO document_versions (id, document_id, raw_artifact_id, parser_version, full_text, source_url, fetched_at, legal_status, content_hash, created_at) VALUES (2, 1, 1, 'p2', 'x', 'u', {now}, 'unknown', 'h', {now})"
        ))
        assert c.execute(text("SELECT source_key FROM document_versions WHERE id = 2")).scalar_one() == "lawphil"
    engine.dispose()
