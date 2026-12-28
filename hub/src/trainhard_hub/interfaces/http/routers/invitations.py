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
    athlete_display_name,
    hash_invite_token,
)
from trainhard_hub.domain.invitations.service import (
    accept_invitation,
    create_invitation,
    decline_invitation,
    list_received_invitations,
    peek_invitation,
    replace_invitation_link,
)
from trainhard_hub.infrastructure.database.models import Athlete, Invitation, User
from trainhard_hub.interfaces.http.deps import get_current_active_user, get_session

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


class InvitationCreateIn(BaseModel):
    kind: InvitationKind
    athlete_id: uuid.UUID | None = None
    invitee_email: EmailStr | None = None
    expires_in_days: int = Field(default=7, ge=1, le=30)
    can_manage_integrations: bool = False


class InvitationCreatedOut(BaseModel):
    invitation_id: uuid.UUID
    accept_url: str
    raw_token: str
    expires_at: datetime


class InvitationOut(BaseModel):
    id: uuid.UUID
    kind: InvitationKind
    athlete_id: uuid.UUID | None
    athlete_display: str | None = None
    invitee_email: str | None
    expires_at: datetime
    accepted_at: datetime | None
    declined_at: datetime | None
    can_manage_integrations: bool = False
    accept_url: str | None = None


class InvitationPeekOut(BaseModel):
    kind: InvitationKind
    inviter_name: str | None
    inviter_email: str | None
    athlete_display: str | None
    is_claim: bool = False
    invitee_email: str | None
    expires_at: datetime
    accepted_at: datetime | None
    declined_at: datetime | None
    can_manage_integrations: bool = False
    claim_workout_count: int | None = None
    claim_can_manage_integrations: bool | None = None


class ReceivedInvitationOut(BaseModel):
    id: uuid.UUID
    kind: InvitationKind
    inviter_name: str | None
    inviter_email: str | None
    athlete_display: str | None
    is_claim: bool = False
    expires_at: datetime
    can_manage_integrations: bool = False


class AcceptIn(BaseModel):
    raw_token: str
    can_manage_integrations: bool = False


class AcceptByIdIn(BaseModel):
    can_manage_integrations: bool = False


class DeclineIn(BaseModel):
    raw_token: str


class ReplaceLinkIn(BaseModel):
    expires_in_days: int = Field(default=7, ge=1, le=30)


class AcceptOut(BaseModel):
    user: UserSummary


def _accept_url(raw_token: str) -> str:
    return f"/invite/{raw_token}"


def _require_in_app_invitee(session: Session, invitation_id: uuid.UUID, user: User) -> Invitation:
    invitation = session.get(Invitation, invitation_id)
    if (
        not user.email_verified
        or invitation is None
        or invitation.invitee_email is None
        or invitation.invitee_email.lower() != user.email.lower()
    ):
        raise HTTPException(status_code=404, detail="Invitation not found")
    return invitation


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
        can_manage_integrations=body.can_manage_integrations,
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
    athlete_ids = {row.athlete_id for row in rows if row.athlete_id is not None}
    athletes = (
        {
            athlete.id: athlete
            for athlete in session.scalars(select(Athlete).where(Athlete.id.in_(athlete_ids))).all()
        }
        if athlete_ids
        else {}
    )
    return [
        InvitationOut(
            id=row.id,
            kind=row.kind,  # type: ignore[arg-type]
            athlete_id=row.athlete_id,
            athlete_display=(
                athlete_display_name(athletes.get(row.athlete_id))
                if row.athlete_id is not None
                else None
            ),
            invitee_email=row.invitee_email,
            expires_at=row.expires_at,
            accepted_at=row.accepted_at,
            declined_at=row.declined_at,
            can_manage_integrations=row.can_manage_integrations,
        )
        for row in rows
    ]


@router.get("/received", response_model=list[ReceivedInvitationOut])
def list_received(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[ReceivedInvitationOut]:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return [ReceivedInvitationOut(**item) for item in list_received_invitations(session, user=user)]


@router.post("/decline", status_code=204)
def decline_by_token(
    body: DeclineIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    token_hash = hash_invite_token(body.raw_token)
    invitation = session.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    decline_invitation(session, invitation=invitation, user=user)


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


@router.post("/{invitation_id}/accept", response_model=AcceptOut)
def accept_invitation_by_id(
    invitation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
    body: AcceptByIdIn | None = None,
) -> AcceptOut:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    invitation = _require_in_app_invitee(session, invitation_id, user)
    summary = accept_invitation(
        session,
        invitation=invitation,
        user=user,
        can_manage_integrations=body.can_manage_integrations if body is not None else False,
    )
    return AcceptOut(user=summary)


@router.post("/{invitation_id}/decline", status_code=204)
def decline_invitation_by_id(
    invitation_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    invitation = _require_in_app_invitee(session, invitation_id, user)
    decline_invitation(session, invitation=invitation, user=user)


@router.post("/{invitation_id}/link", response_model=InvitationCreatedOut)
def replace_invitation_link_route(
    invitation_id: uuid.UUID,
    body: ReplaceLinkIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> InvitationCreatedOut:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    invitation, raw_token = replace_invitation_link(
        session,
        invitation_id=invitation_id,
        inviter=user,
        expires_in_days=body.expires_in_days,
    )
    return InvitationCreatedOut(
        invitation_id=invitation.id,
        accept_url=_accept_url(raw_token),
        raw_token=raw_token,
        expires_at=invitation.expires_at,
    )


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
    summary = accept_invitation(
        session,
        invitation=invitation,
        user=user,
        can_manage_integrations=body.can_manage_integrations,
    )
    return AcceptOut(user=summary)
