"""Account and invitation business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from trainhard_hub.domain.exceptions import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
)
from trainhard_hub.domain.identity.service import (
    InvitationKind,
    UserSummary,
    athlete_display_name,
    coach_can_manage_workspace,
    create_workspace,
    find_athlete_for_user,
    generate_invite_token,
    hash_invite_token,
    user_display_name,
    user_summary,
)
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    CoachAthlete,
    Invitation,
    User,
)


def _locked_invitation(session: Session, invitation_id: uuid.UUID) -> Invitation:
    invitation = session.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if invitation is None:
        raise NotFoundError("Invitation not found")
    return invitation


def accept_invitation(
    session: Session,
    *,
    invitation: Invitation,
    user: User,
) -> UserSummary:
    locked = _locked_invitation(session, invitation.id)
    if locked.accepted_at is not None:
        raise DomainError("Invitation already accepted")
    if locked.declined_at is not None:
        raise DomainError("Invitation declined")
    if locked.expires_at < datetime.now(UTC):
        raise DomainError("Invitation expired")
    if locked.inviter_user_id == user.id:
        raise DomainError("Cannot accept your own invitation")
    if locked.invitee_email and locked.invitee_email.lower() != user.email:
        raise ForbiddenError("This invitation was sent to a different email address")

    if locked.kind == "coach_invites_athlete":
        if locked.athlete_id is None:
            inviter = session.get(User, locked.inviter_user_id)
            if inviter is None or not inviter.is_coach:
                raise ConflictError("Inviter is no longer a coach")
            athlete = find_athlete_for_user(session, user)
            if athlete is None:
                athlete = create_workspace(session, owner_user_id=user.id)
            if session.get(CoachAthlete, (locked.inviter_user_id, athlete.id)) is None:
                session.add(
                    CoachAthlete(coach_user_id=locked.inviter_user_id, athlete_id=athlete.id)
                )
            locked.athlete_id = athlete.id
            user.is_athlete = True
        else:
            athlete = session.get(Athlete, locked.athlete_id)
            if athlete is None:
                raise NotFoundError("Workspace not found")
            if athlete.owner_user_id is not None and athlete.owner_user_id != user.id:
                raise ConflictError("This workspace already has an owner")
            existing_owned = find_athlete_for_user(session, user)
            if existing_owned is not None and existing_owned.id != athlete.id:
                raise ConflictError("You already own a workspace")
            athlete.owner_user_id = user.id
            user.is_athlete = True
    elif locked.kind == "athlete_invites_coach":
        if locked.athlete_id is None:
            raise DomainError("Invitation has no workspace")
        athlete = session.get(Athlete, locked.athlete_id)
        if athlete is None:
            raise NotFoundError("Workspace not found")
        if session.get(CoachAthlete, (user.id, athlete.id)) is None:
            session.add(CoachAthlete(coach_user_id=user.id, athlete_id=athlete.id))
        user.is_coach = True
    else:
        raise DomainError("Unknown invitation kind")

    locked.accepted_at = datetime.now(UTC)
    locked.accepted_by_user_id = user.id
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
        # Without a workspace this is a coaching request; with one it is a claim.
        if athlete_id is not None and not coach_can_manage_workspace(session, inviter, athlete_id):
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

    if athlete_id is not None and session.get(Athlete, athlete_id) is None:
        raise NotFoundError("Workspace not found")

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


def decline_invitation(
    session: Session,
    *,
    invitation: Invitation,
    user: User,
) -> None:
    locked = _locked_invitation(session, invitation.id)
    if locked.accepted_at is not None:
        raise DomainError("Invitation already accepted")
    if locked.declined_at is not None:
        raise DomainError("Invitation already declined")
    if locked.expires_at < datetime.now(UTC):
        raise DomainError("Invitation expired")
    if locked.invitee_email and locked.invitee_email.lower() != user.email:
        raise ForbiddenError("This invitation was sent to a different email address")
    locked.declined_at = datetime.now(UTC)
    session.flush()


def replace_invitation_link(
    session: Session,
    *,
    invitation_id: uuid.UUID,
    inviter: User,
    expires_in_days: int,
) -> tuple[Invitation, str]:
    locked = session.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked is None or locked.inviter_user_id != inviter.id:
        raise NotFoundError("Invitation not found")
    if locked.accepted_at is not None:
        raise DomainError("Cannot replace an accepted invitation")
    if locked.declined_at is not None:
        raise DomainError("Cannot replace a declined invitation")
    raw_token = generate_invite_token()
    locked.token_hash = hash_invite_token(raw_token)
    locked.expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)
    session.flush()
    return locked, raw_token


def list_received_invitations(session: Session, *, user: User) -> list[dict]:
    if not user.email_verified:
        return []
    rows = session.scalars(
        select(Invitation)
        .where(
            Invitation.invitee_email.is_not(None),
            func.lower(Invitation.invitee_email) == user.email.lower(),
            Invitation.accepted_at.is_(None),
            Invitation.declined_at.is_(None),
            Invitation.expires_at >= datetime.now(UTC),
        )
        .order_by(Invitation.expires_at)
    ).all()
    items: list[dict] = []
    for invitation in rows:
        inviter = session.get(User, invitation.inviter_user_id)
        athlete = (
            session.get(Athlete, invitation.athlete_id)
            if invitation.athlete_id is not None
            else None
        )
        items.append(
            {
                "id": invitation.id,
                "kind": invitation.kind,
                "inviter_name": user_display_name(inviter),
                "inviter_email": inviter.email if inviter else None,
                "athlete_display": athlete_display_name(athlete),
                "expires_at": invitation.expires_at,
            }
        )
    return items


def remove_coach_link(
    session: Session,
    *,
    athlete_id: uuid.UUID,
    coach_user_id: uuid.UUID,
    user: User,
) -> None:
    athlete = session.scalar(
        select(Athlete)
        .where(Athlete.id == athlete_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if athlete is None:
        raise NotFoundError("Workspace not found")
    is_owner = athlete.owner_user_id == user.id
    if not is_owner and session.get(CoachAthlete, (user.id, athlete_id)) is None:
        raise NotFoundError("Workspace not found")
    if not is_owner and coach_user_id != user.id:
        raise ForbiddenError("Only the workspace owner or the coach can remove this link")
    link = session.get(CoachAthlete, (coach_user_id, athlete_id))
    if link is None:
        raise NotFoundError("Coach link not found")
    if athlete.owner_user_id is None:
        remaining = session.scalar(
            select(func.count())
            .select_from(CoachAthlete)
            .where(CoachAthlete.athlete_id == athlete_id)
        )
        if remaining == 1:
            raise ConflictError(
                "The athlete must claim this workspace before its last coach can leave"
            )
    if athlete.tp_connected_by_user_id == coach_user_id:
        athlete.tp_connected_by_user_id = None
    session.delete(link)
    session.flush()


def peek_invitation(session: Session, raw_token: str) -> dict:
    token_hash = hash_invite_token(raw_token)
    invitation = session.scalar(select(Invitation).where(Invitation.token_hash == token_hash))
    if invitation is None:
        raise NotFoundError("Invitation not found")
    inviter = session.get(User, invitation.inviter_user_id)
    athlete = (
        session.get(Athlete, invitation.athlete_id) if invitation.athlete_id is not None else None
    )
    return {
        "kind": invitation.kind,
        "inviter_name": user_display_name(inviter),
        "inviter_email": inviter.email if inviter else None,
        "athlete_display": athlete_display_name(athlete),
        "invitee_email": invitation.invitee_email,
        "expires_at": invitation.expires_at,
        "accepted_at": invitation.accepted_at,
        "declined_at": invitation.declined_at,
    }
