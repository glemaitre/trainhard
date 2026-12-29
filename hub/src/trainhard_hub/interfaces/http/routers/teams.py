"""Coach-scoped roster team endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from trainhard_hub.domain.athletes.teams import create_team, delete_team, list_teams, update_team
from trainhard_hub.infrastructure.database.models import User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session
from trainhard_hub.interfaces.http.schemas import CoachTeamCreateIn, CoachTeamOut, CoachTeamPatchIn

router = APIRouter()


@router.get("/api/teams", response_model=list[CoachTeamOut])
def get_teams(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[CoachTeamOut]:
    return [CoachTeamOut.model_validate(team) for team in list_teams(session, user=current_user)]


@router.post("/api/teams", response_model=CoachTeamOut, status_code=status.HTTP_201_CREATED)
def post_team(
    body: CoachTeamCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> CoachTeamOut:
    return CoachTeamOut.model_validate(
        create_team(session, user=current_user, name=body.name, color=body.color)
    )


@router.patch("/api/teams/{team_id}", response_model=CoachTeamOut)
def patch_team(
    team_id: uuid.UUID,
    body: CoachTeamPatchIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> CoachTeamOut:
    return CoachTeamOut.model_validate(
        update_team(
            session,
            team_id=team_id,
            user=current_user,
            name=body.name,
            color=body.color,
        )
    )


@router.delete("/api/teams/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_team(
    team_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    delete_team(session, team_id=team_id, user=current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
