"""Account and invitation business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard.domain.exceptions import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
)
from trainhard.domain.identity.service import (
    InvitationKind,
    RoleChoice,
    UserSummary,
    athlete_display_name,
    coach_can_manage_workspace,
    create_user_with_roles,
    create_workspace,
    find_athlete_for_user,
    generate_invite_token,
    hash_invite_token,
    user_summary,
)
from trainhard.infrastructure.database.models import Athlete, CoachAthlete, Invitation, User


def accept_invitation(
    session: Session,
    *,
    invitation: Invitation,
    user: User,
) -> UserSummary:
    if invitation.accepted_at is not None:
        raise DomainError("Invitation already accepted")
    if invitation.expires_at < datetime.now(UTC):
        raise DomainError("Invitation expired")
    if invitation.invitee_email and invitation.invitee_email.lower() != user.email:
        raise ForbiddenError("This invitation was sent to a different email address")

    athlete = session.get(Athlete, invitation.athlete_id)
    if athlete is None:
        raise NotFoundError("Workspace not found")

    if invitation.kind == "coach_invites_athlete":
        if athlete.owner_user_id is not None and athlete.owner_user_id != user.id:
            raise ConflictError("This workspace already has an owner")
        existing_owned = find_athlete_for_user(session, user)
        if existing_owned is not None and existing_owned.id != athlete.id:
            raise ConflictError("You already own a workspace")
        athlete.owner_user_id = user.id
        user.is_athlete = True
    elif invitation.kind == "athlete_invites_coach":
        if session.get(CoachAthlete, (user.id, athlete.id)) is not None:
            pass
        else:
            session.add(
                CoachAthlete(coach_user_id=user.id, athlete_id=athlete.id)
            )
        user.is_coach = True
    else:
        raise DomainError("Unknown invitation kind")

    invitation.accepted_at = datetime.now(UTC)
    invitation.accepted_by_user_id = user.id
    session.flush()
    return user_summary(session, user)


def create_invitation(
    session: Session,
    *,
    inviter: User,
    kind: InvitationKind,
    athlete_id: uuid.UUID | None,
    invitee_email: str | None,
    expires_in_days: int,
) -> tuple[Invitation, str]:
    if kind == "coach_invites_athlete":
        if not inviter.is_coach:
            raise ForbiddenError("Coach role required")
        if athlete_id is None:
            athlete = create_workspace(session, owner_user_id=None)
            athlete_id = athlete.id
        elif not coach_can_manage_workspace(session, inviter, athlete_id):
            raise ForbiddenError("Cannot invite to this workspace")
    elif kind == "athlete_invites_coach":
        if not inviter.is_athlete:
            raise ForbiddenError("Athlete role required")
        owned = find_athlete_for_user(session, inviter)
        if owned is None:
            raise DomainError("No owned workspace")
        athlete_id = athlete_id or owned.id
        if athlete_id != owned.id:
            raise ForbiddenError("Can only invite coaches to your own workspace")
    else:
        raise DomainError("Unknown invitation kind")

    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        raise NotFoundError("Workspace not found")

    if kind == "coach_invites_athlete":
        if session.get(CoachAthlete, (inviter.id, athlete_id)) is None:
            session.add(CoachAthlete(coach_user_id=inviter.id, athlete_id=athlete_id))

    raw_token = generate_invite_token()
    invitation = Invitation(
        token_hash=hash_invite_token(raw_token),
        kind=kind,
        inviter_user_id=inviter.id,
        athlete_id=athlete_id,
        invitee_email=invitee_email.lower().strip() if invitee_email else None,
        expires_at=datetime.now(UTC) + timedelta(days=expires_in_days),
    )
    session.add(invitation)
    session.flush()
    return invitation, raw_token


def peek_invitation(session: Session, raw_token: str) -> dict:
    token_hash = hash_invite_token(raw_token)
    invitation = session.scalar(
        select(Invitation).where(Invitation.token_hash == token_hash)
    )
    if invitation is None:
        raise NotFoundError("Invitation not found")
    inviter = session.get(User, invitation.inviter_user_id)
    athlete = session.get(Athlete, invitation.athlete_id)
    return {
        "kind": invitation.kind,
        "inviter_display": inviter.email if inviter else None,
        "athlete_display": athlete_display_name(athlete),
        "invitee_email": invitation.invitee_email,
        "expires_at": invitation.expires_at,
        "accepted_at": invitation.accepted_at,
    }


def register_and_accept(
    session: Session,
    *,
    raw_token: str,
    email: str,
    password: str,
    role: RoleChoice,
) -> tuple[User, str]:
    token_hash = hash_invite_token(raw_token)
    invitation = session.scalar(
        select(Invitation).where(Invitation.token_hash == token_hash)
    )
    if invitation is None:
        raise NotFoundError("Invitation not found")
    try:
        # coach_invites_athlete attaches the invitee's owned workspace; creating
        # a second empty one here would then conflict in accept_invitation.
        user = create_user_with_roles(
            session,
            email=email,
            password=password,
            role=role,
            provision_workspace=invitation.kind != "coach_invites_athlete",
        )
    except ValueError as exc:
        raise DomainError(str(exc)) from exc
    accept_invitation(session, invitation=invitation, user=user)
    return user, str(user.id)
