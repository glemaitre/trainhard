"""Coach-scoped roster teams and athlete assignments."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trainhard_hub.domain.exceptions import ConflictError, DomainError, NotFoundError
from trainhard_hub.domain.identity.service import require_athlete_access
from trainhard_hub.infrastructure.database.models import CoachTeam, CoachTeamMember, User

TEAM_COLORS = ("#f97316", "#0ea5e9", "#10b981", "#8b5cf6", "#ec4899")
DEFAULT_TEAM_COLOR = TEAM_COLORS[0]
_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _name(value: str) -> str:
    name = value.strip()
    if not name:
        raise DomainError("Team name must not be empty")
    if len(name) > 80:
        raise DomainError("Team name must be at most 80 characters")
    return name


def _color(value: str) -> str:
    color = value.strip().lower()
    if _HEX_COLOR.fullmatch(color) is None:
        raise DomainError("Team color must be a hex color in #rrggbb format")
    return color


def _owned_team(session: Session, team_id: uuid.UUID, user: User) -> CoachTeam:
    team = session.get(CoachTeam, team_id)
    if team is None or team.coach_user_id != user.id:
        raise NotFoundError("Team not found")
    return team


def list_teams(session: Session, *, user: User) -> list[CoachTeam]:
    return list(
        session.scalars(
            select(CoachTeam)
            .where(CoachTeam.coach_user_id == user.id)
            .order_by(func.lower(CoachTeam.name), CoachTeam.id)
        ).all()
    )


def create_team(
    session: Session,
    *,
    user: User,
    name: str,
    color: str = DEFAULT_TEAM_COLOR,
) -> CoachTeam:
    team = CoachTeam(coach_user_id=user.id, name=_name(name), color=_color(color))
    session.add(team)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        raise ConflictError("A team with this name already exists") from exc
    return team


def update_team(
    session: Session,
    *,
    team_id: uuid.UUID,
    user: User,
    name: str | None = None,
    color: str | None = None,
) -> CoachTeam:
    team = _owned_team(session, team_id, user)
    if name is not None:
        team.name = _name(name)
    if color is not None:
        team.color = _color(color)
    session.add(team)
    try:
        with session.begin_nested():
            session.flush()
    except IntegrityError as exc:
        raise ConflictError("A team with this name already exists") from exc
    return team


def delete_team(session: Session, *, team_id: uuid.UUID, user: User) -> None:
    team = _owned_team(session, team_id, user)
    session.delete(team)
    session.flush()


def set_athlete_team(
    session: Session,
    *,
    athlete_id: uuid.UUID,
    team_id: uuid.UUID | None,
    user: User,
) -> uuid.UUID | None:
    require_athlete_access(session, athlete_id, user)
    if team_id is not None:
        _owned_team(session, team_id, user)
    if team_id is None:
        session.execute(
            delete(CoachTeamMember).where(
                CoachTeamMember.coach_user_id == user.id,
                CoachTeamMember.athlete_id == athlete_id,
            )
        )
        return None
    session.execute(
        pg_insert(CoachTeamMember)
        .values(coach_user_id=user.id, athlete_id=athlete_id, team_id=team_id)
        .on_conflict_do_update(
            index_elements=["coach_user_id", "athlete_id"],
            set_={"team_id": team_id},
        )
    )
    return team_id
