from alembic import context
from sqlalchemy import Connection

from app.config.settings import load_settings
from app.infrastructure.database.engine import create_sqlite_engine
from app.models import Base
from app.models.base import UtcDateTime

config = context.config


def _render_item(type_, obj, autogen_context):
    # Migrations must not import app types (they may change later); UtcDateTime is stored as plain text.
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return "sa.String(length=40)"
    return False


def _run(connection: Connection) -> None:
    # render_as_batch: SQLite cannot ALTER most constraints, so later migrations rebuild tables.
    context.configure(
        connection=connection, target_metadata=Base.metadata, render_as_batch=True, render_item=_render_item
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline (SQL script) migrations are not supported")

passed_in = config.attributes.get("connection")
if passed_in is not None:
    _run(passed_in)
else:
    engine = create_sqlite_engine(load_settings().database_path)
    with engine.connect() as connection:
        _run(connection)
    engine.dispose()
