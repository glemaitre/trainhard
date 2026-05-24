"""User profile routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from trainhard.auth import (
    UserSummary,
    create_workspace,
    find_athlete_for_user,
    get_current_active_user,
    user_summary,
)
from trainhard.db import session_scope
from trainhard.models import Athlete, CoachAthlete, User

router = APIRouter(prefix="/api/users", tags=["users"])


class RolesPatchIn(BaseModel):
    is_coach: bool | None = None
    is_athlete: bool | None = None


@router.get("/me", response_model=UserSummary)
def read_users_me(
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> UserSummary:
    with session_scope() as session:
        user = session.get(User, current_user.id)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        return user_summary(session, user)


@router.patch("/me/roles", response_model=UserSummary)
def patch_user_roles(
    body: RolesPatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> UserSummary:
    with session_scope() as session:
        user = session.get(User, current_user.id)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")

        new_coach = user.is_coach if body.is_coach is None else body.is_coach
        new_athlete = user.is_athlete if body.is_athlete is None else body.is_athlete
        if not new_coach and not new_athlete:
            raise HTTPException(status_code=400, detail="At least one role required")

        if user.is_coach and not new_coach:
            count = session.scalar(
                select(func.count())
                .select_from(CoachAthlete)
                .where(CoachAthlete.coach_user_id == user.id)
            )
            if count and count > 0:
                raise HTTPException(
                    status_code=409,
                    detail="Remove coach links before disabling coach role",
                )

        user.is_coach = new_coach
        user.is_athlete = new_athlete

        if new_athlete and find_athlete_for_user(session, user) is None:
            create_workspace(session, owner_user_id=user.id)

        session.flush()
        return user_summary(session, user)
