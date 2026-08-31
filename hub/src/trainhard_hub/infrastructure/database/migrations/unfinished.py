"""Detect Alembic revisions whose upgrade() is still a stub."""

from __future__ import annotations

import ast
import inspect
import logging
import textwrap

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Connection

log = logging.getLogger(__name__)


class EmptyUpgradeError(RuntimeError):
    """Pending revision(s) have an empty upgrade(); nothing was stamped."""

    def __init__(self, revision_ids: list[str]) -> None:
        self.revision_ids = revision_ids
        listed = ", ".join(revision_ids)
        super().__init__(
            f"Unfinished migration(s) {listed}; fill in upgrade() before applying."
        )


def upgrade_is_empty(source: str) -> bool:
    """True when upgrade() is only ``pass`` or ``raise NotImplementedError``."""
    tree = ast.parse(textwrap.dedent(source))
    func = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "upgrade"
    )
    body = list(func.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    if len(body) != 1:
        return False
    stmt = body[0]
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.Raise) and stmt.exc is not None:
        target = stmt.exc.func if isinstance(stmt.exc, ast.Call) else stmt.exc
        name = (
            target.id
            if isinstance(target, ast.Name)
            else target.attr
            if isinstance(target, ast.Attribute)
            else None
        )
        return name == "NotImplementedError"
    return False


def empty_pending_revisions(config: Config, current_rev: str | None) -> list[str]:
    """Revision ids on the upgrade path whose upgrade() is still a stub."""
    script = ScriptDirectory.from_config(config)
    empty: list[str] = []
    for rev in reversed(list(script.iterate_revisions("heads", current_rev))):
        source = inspect.getsource(rev.module.upgrade)
        if upgrade_is_empty(source):
            empty.append(rev.revision)
    return empty


def abort_if_pending_upgrade_empty(config: Config, connection: Connection) -> None:
    """Raise EmptyUpgradeError before Alembic can stamp a stub revision."""
    context = MigrationContext.configure(connection)
    current = context.get_current_revision()
    empty = empty_pending_revisions(config, current)
    if not empty:
        return
    log.warning("Not applying unfinished migration(s): %s", ", ".join(empty))
    raise EmptyUpgradeError(empty)
