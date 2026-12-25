"""Database engine + session helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from trainhard_hub.common.config import Settings

_engine: Engine | None = None
_SessionFactory: sessionmaker[Session] | None = None

_REPO_ROOT = Path(__file__).resolve().parents[5]


class SchemaRevisionError(RuntimeError):
    """The database revision does not match the revision expected by the code."""


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine, _SessionFactory
    if _engine is None:
        settings = settings or Settings.load()
        _engine = create_engine(settings.db_url, future=True)
        _SessionFactory = sessionmaker(_engine, expire_on_commit=False, future=True)
    return _engine


def reset_engine() -> None:
    global _engine, _SessionFactory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionFactory = None


def ensure_database(settings: Settings | None = None) -> None:
    """Create the selected database when missing, without changing existing data."""
    settings = settings or Settings.load()
    admin_url = make_url(settings.db_url).set(database="postgres")
    engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": settings.db.name},
            ).scalar()
            if not exists:
                quoted_name = settings.db.name.replace('"', '""')
                connection.execute(text(f'CREATE DATABASE "{quoted_name}"'))
    finally:
        engine.dispose()


@contextmanager
def session_scope() -> Iterator[Session]:
    if _SessionFactory is None:
        get_engine()
    assert _SessionFactory is not None
    session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_schema() -> None:
    """Apply Alembic migrations to head."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(_REPO_ROOT / "alembic.ini"), attributes={"configure_logger": False})
    command.upgrade(cfg, "head")


def check_schema_revision() -> None:
    """Check the database revision without applying migrations or creating tables."""
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    cfg = Config(str(_REPO_ROOT / "alembic.ini"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with get_engine().connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    if current != head:
        raise SchemaRevisionError(
            f"database is at revision {current or '<none>'} but the code expects {head}; "
            'run "trainhard db init" to migrate the database'
        )
