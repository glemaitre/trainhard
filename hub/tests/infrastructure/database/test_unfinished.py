from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from trainhard_hub.infrastructure.database.migrations.unfinished import (
    empty_pending_revisions,
    upgrade_is_empty,
)


def test_pass_is_empty() -> None:
    assert upgrade_is_empty("def upgrade() -> None:\n    pass\n")


def test_not_implemented_is_empty() -> None:
    assert upgrade_is_empty(
        "def upgrade() -> None:\n"
        '    raise NotImplementedError("Fill in this migration before applying it")\n'
    )
    assert upgrade_is_empty("def upgrade() -> None:\n    raise NotImplementedError\n")


def test_docstring_then_pass_is_empty() -> None:
    assert upgrade_is_empty('def upgrade() -> None:\n    """stub"""\n    pass\n')


def test_real_upgrade_is_not_empty() -> None:
    assert not upgrade_is_empty(
        "def upgrade() -> None:\n    op.add_column('workouts', sa.Column('block_layout'))\n"
    )


def test_not_implemented_after_op_is_not_empty() -> None:
    assert not upgrade_is_empty(
        "def upgrade() -> None:\n    op.drop_column('t', 'c')\n    raise NotImplementedError\n"
    )


def test_shipped_revisions_are_not_empty() -> None:
    cfg = Config(str(Path(__file__).resolve().parents[4] / "alembic.ini"))
    assert empty_pending_revisions(cfg, None) == []
