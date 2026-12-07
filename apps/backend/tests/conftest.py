import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import Settings
from app.infrastructure.database.engine import create_session_factory, create_sqlite_engine
from app.infrastructure.database.migrations import upgrade_to_head


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def engine(settings) -> Engine:
    """A migrated database in a fresh temporary data directory."""
    engine = create_sqlite_engine(settings.database_path)
    upgrade_to_head(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine) -> sessionmaker[Session]:
    return create_session_factory(engine)
