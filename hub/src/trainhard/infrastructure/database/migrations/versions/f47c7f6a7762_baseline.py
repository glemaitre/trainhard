"""Baseline schema matching current SQLAlchemy models.

Revision ID: f47c7f6a7762
Revises:
Create Date: 2026-08-21
"""

from __future__ import annotations

from typing import Sequence, Union

from trainhard.infrastructure.database.models import Base

revision: str = "f47c7f6a7762"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from alembic import op

    bind = op.get_bind()
    Base.metadata.create_all(bind)


def downgrade() -> None:
    from alembic import op

    bind = op.get_bind()
    Base.metadata.drop_all(bind)
