"""Database engine + session helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from trainhard.config import Settings
from trainhard.models import Base

_engine: Engine | None = None
_SessionFactory: sessionmaker[Session] | None = None


def get_engine(settings: Settings | None = None) -> Engine:
    global _engine, _SessionFactory
    if _engine is None:
        settings = settings or Settings.load()
        _engine = create_engine(settings.db_url, future=True)
        _SessionFactory = sessionmaker(_engine, expire_on_commit=False, future=True)
    return _engine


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
    """Create all tables. Idempotent.

    Also runs lightweight ``ALTER TABLE ... ADD COLUMN IF NOT EXISTS`` for
    columns added after the initial schema was generated, so a running
    database can be upgraded by re-running ``trainhard db init``.
    """
    engine = get_engine()
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE athletes "
                "ADD COLUMN IF NOT EXISTS settings JSONB"
            )
        )
        conn.execute(
            text(
                "ALTER TABLE athletes "
                "ADD COLUMN IF NOT EXISTS settings_synced_at TIMESTAMPTZ"
            )
        )
