"""Invitation routes."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard_hub.domain.identity.service import (
    InvitationKind,
    UserSummary,
    hash_invite_token,
)
from trainhard_hub.domain.invitations.service import (
    accept_invitation,
    create_invitation,
    peek_invitation,
)
from trainhard_hub.infrastructure.database.models import Invitation, User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


class InvitationCreateIn(BaseModel):
    kind: InvitationKind
    athlete_id: uuid.UUID | None = None
    invitee_email: EmailStr | None = None
    expires_in_days: int = Field(default=7, ge=1, le=30)


class InvitationCreatedOut(BaseModel):
    invitation_id: uuid.UUID
    accept_url: str
    raw_token: str
    expires_at: datetime


class InvitationOut(BaseModel):
    id: uuid.UUID
    kind: InvitationKind
    athlete_id: uuid.UUID
    invitee_email: str | None
    expires_at: datetime
    accepted_at: datetime | None
    accept_url: str | None = None


class InvitationPeekOut(BaseModel):
    kind: InvitationKind
    inviter_display: str | None
    athlete_display: str | None
    invitee_email: str | None
    expires_at: datetime
    accepted_at: datetime | None


class AcceptIn(BaseModel):
    raw_token: str


class AcceptOut(BaseModel):
    user: UserSummary


def _accept_url(raw_token: str) -> str:
    return f"/invite/{raw_token}"


@router.post("", response_model=InvitationCreatedOut)
def send_invitation(
    body: InvitationCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> InvitationCreatedOut:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    invitation, raw_token = create_invitation(
        session,
        inviter=user,
        kind=body.kind,
        athlete_id=body.athlete_id,
        invitee_email=body.invitee_email,
        expires_in_days=body.expires_in_days,
    )
    return InvitationCreatedOut(
        invitation_id=invitation.id,
        accept_url=_accept_url(raw_token),
        raw_token=raw_token,
        expires_at=invitation.expires_at,
    )


@router.get("", response_model=list[InvitationOut])
def list_invitations(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[InvitationOut]:
    rows = session.scalars(
        select(Invitation)
        .where(Invitation.inviter_user_id == current_user.id)
        .order_by(Invitation.expires_at.desc())
    ).all()
    return [
        InvitationOut(
            id=row.id,
            kind=row.kind,  # type: ignore[arg-type]
            athlete_id=row.athlete_id,
            invitee_email=row.invitee_email,
            expires_at=row.expires_at,
            accepted_at=row.accepted_at,
        )
        for row in rows
    ]


@router.delete("/{invitation_id}", status_code=204)
def revoke_invitation(
    invitation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    row = session.get(Invitation, invitation_id)
    if row is None or row.inviter_user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if row.accepted_at is not None:
        raise HTTPException(status_code=400, detail="Cannot revoke accepted invite")
    session.delete(row)


@router.get("/peek/{raw_token}", response_model=InvitationPeekOut)
def peek_invite(
    raw_token: str,
    session: Annotated[Session, Depends(get_session)],
) -> InvitationPeekOut:
    data = peek_invitation(session, raw_token)
    return InvitationPeekOut(**data)


@router.post("/accept", response_model=AcceptOut)
def accept_invite(
    body: AcceptIn,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> AcceptOut:
    token_hash = hash_invite_token(body.raw_token)
    invitation = session.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    summary = accept_invitation(session, invitation=invitation, user=user)
    return AcceptOut(user=summary)
