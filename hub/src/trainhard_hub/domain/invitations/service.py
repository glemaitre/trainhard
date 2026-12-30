"""Account and invitation business logic."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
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
    require_athlete_access,
    user_display_name,
    user_summary,
)
from trainhard_hub.infrastructure.database.models import (
    Athlete,
    AthleteLabTest,
    AthleteRecoveryDay,
    AthleteThresholdEvent,
    CoachAthlete,
    CoachTeamMember,
    Invitation,
    PlannedWorkout,
    SavedRoute,
    User,
    Workout,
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


def _locked_workspace(session: Session, athlete_id: uuid.UUID) -> Athlete:
    athlete = session.scalar(
        select(Athlete)
        .where(Athlete.id == athlete_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if athlete is None:
        raise NotFoundError("Workspace not found")
    return athlete


def _locked_owned_workspace(session: Session, user_id: uuid.UUID) -> Athlete | None:
    return session.scalar(
        select(Athlete)
        .where(Athlete.owner_user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


_WORKSPACE_DATA_TABLES = (
    ("workouts", Workout),
    ("planned_workouts", PlannedWorkout),
    ("saved_routes", SavedRoute),
    ("threshold_events", AthleteThresholdEvent),
    ("recovery_days", AthleteRecoveryDay),
    ("lab_tests", AthleteLabTest),
    ("coach_links", CoachAthlete),
)


def _workspace_data_blockers(session: Session, athlete: Athlete) -> dict[str, int]:
    blockers: dict[str, int] = {}
    for name, model in _WORKSPACE_DATA_TABLES:
        count = (
            session.scalar(
                select(func.count()).select_from(model).where(model.athlete_id == athlete.id)
            )
            or 0
        )
        if count:
            blockers[name] = int(count)
    if athlete.tp_athlete_id is not None or athlete.tp_connected_by_user_id is not None:
        blockers["trainingpeaks"] = 1
    if (
        athlete.polar_user_id is not None
        or athlete.polar_access_token_encrypted is not None
        or athlete.polar_connected_at is not None
    ):
        blockers["polar"] = 1
    return blockers


def accept_invitation(
    session: Session,
    *,
    invitation: Invitation,
    user: User,
    can_manage_integrations: bool = False,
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
                    CoachAthlete(
                        coach_user_id=locked.inviter_user_id,
                        athlete_id=athlete.id,
                        can_manage_integrations=can_manage_integrations,
                    )
                )
            locked.athlete_id = athlete.id
            user.is_athlete = True
        else:
            athlete = _locked_workspace(session, locked.athlete_id)
            if athlete.owner_user_id is not None:
                raise ConflictError("This workspace already has an owner")
            existing_owned = _locked_owned_workspace(session, user.id)
            if existing_owned is not None and existing_owned.id != athlete.id:
                blockers = _workspace_data_blockers(session, existing_owned)
                if blockers:
                    summary = ", ".join(f"{count} {name}" for name, count in blockers.items())
                    raise ConflictError(
                        f"Your account already holds training data: {summary}",
                        details={"blockers": blockers},
                    )
                session.delete(existing_owned)
                session.flush()
            athlete.owner_user_id = user.id
            try:
                session.flush()
            except IntegrityError as exc:
                raise ConflictError("You already own a different workspace") from exc
            user.is_athlete = True
    elif locked.kind == "athlete_invites_coach":
        if locked.athlete_id is None:
            raise DomainError("Invitation has no workspace")
        athlete = session.get(Athlete, locked.athlete_id)
        if athlete is None:
            raise NotFoundError("Workspace not found")
        if session.get(CoachAthlete, (user.id, athlete.id)) is None:
            session.add(
                CoachAthlete(
                    coach_user_id=user.id,
                    athlete_id=athlete.id,
                    can_manage_integrations=locked.can_manage_integrations,
                )
            )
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
    can_manage_integrations: bool = False,
) -> tuple[Invitation, str]:
    if kind == "coach_invites_athlete":
        if not inviter.is_coach:
            raise ForbiddenError("Coach role required")
        # Without a workspace this is a coaching request; with one it is a claim.
        if athlete_id is not None:
            if not coach_can_manage_workspace(session, inviter, athlete_id):
                raise ForbiddenError("Cannot invite to this workspace")
            target = session.get(Athlete, athlete_id)
            if target is not None and target.owner_user_id is not None:
                raise ConflictError("This workspace already has an owner")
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
        can_manage_integrations=(
            can_manage_integrations if kind == "athlete_invites_coach" else False
        ),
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
                "is_claim": invitation.kind == "coach_invites_athlete"
                and invitation.athlete_id is not None,
                "expires_at": invitation.expires_at,
                "can_manage_integrations": invitation.can_manage_integrations,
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
    membership = session.get(CoachTeamMember, (coach_user_id, athlete_id))
    if membership is not None:
        session.delete(membership)
    session.delete(link)
    session.flush()


def _require_workspace_owner(session: Session, *, athlete_id: uuid.UUID, user: User) -> Athlete:
    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        raise NotFoundError("Workspace not found")
    if athlete.owner_user_id != user.id:
        raise ForbiddenError("Only the athlete can manage coaches and integrations")
    return athlete


def _locked_coach_link(
    session: Session, *, athlete_id: uuid.UUID, coach_user_id: uuid.UUID
) -> CoachAthlete | None:
    return session.scalar(
        select(CoachAthlete)
        .where(
            CoachAthlete.athlete_id == athlete_id,
            CoachAthlete.coach_user_id == coach_user_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _coach_link_out(session: Session, athlete: Athlete, link: CoachAthlete) -> dict:
    coach = session.get(User, link.coach_user_id)
    return {
        "coach_user_id": link.coach_user_id,
        "name": user_display_name(coach),
        "email": coach.email if coach is not None else None,
        "accepted_at": link.accepted_at,
        "can_manage_integrations": link.can_manage_integrations,
        "integrations_requested_at": link.integrations_requested_at,
        "is_tp_connector": athlete.tp_connected_by_user_id == link.coach_user_id,
    }


def request_integration_access(session: Session, *, athlete_id: uuid.UUID, user: User) -> Athlete:
    athlete = require_athlete_access(session, athlete_id, user)
    if athlete.owner_user_id == user.id:
        raise ForbiddenError("Only a linked coach can request integration access")
    if athlete.owner_user_id is None:
        raise ConflictError("This workspace has no owner to ask for integration access")
    link = _locked_coach_link(session, athlete_id=athlete_id, coach_user_id=user.id)
    if link is None:
        raise ForbiddenError("No access to this workspace")
    if link.can_manage_integrations:
        raise ConflictError("Coach already has integration permission")
    link.integrations_requested_at = datetime.now(UTC)
    session.flush()
    return athlete


def list_coach_links(session: Session, *, athlete_id: uuid.UUID, user: User) -> list[dict]:
    athlete = _require_workspace_owner(session, athlete_id=athlete_id, user=user)
    links = session.scalars(
        select(CoachAthlete)
        .where(CoachAthlete.athlete_id == athlete_id)
        .order_by(CoachAthlete.accepted_at, CoachAthlete.coach_user_id)
        .execution_options(populate_existing=True)
    ).all()
    return [_coach_link_out(session, athlete, link) for link in links]


def set_coach_integration_permission(
    session: Session,
    *,
    athlete_id: uuid.UUID,
    coach_user_id: uuid.UUID,
    allowed: bool,
    user: User,
) -> dict:
    athlete = _require_workspace_owner(session, athlete_id=athlete_id, user=user)
    link = _locked_coach_link(session, athlete_id=athlete_id, coach_user_id=coach_user_id)
    if link is None:
        raise NotFoundError("Coach link not found")
    link.can_manage_integrations = allowed
    link.integrations_requested_at = None
    session.flush()
    return _coach_link_out(session, athlete, link)


def clear_integration_request(
    session: Session,
    *,
    athlete_id: uuid.UUID,
    coach_user_id: uuid.UUID,
    user: User,
) -> None:
    _require_workspace_owner(session, athlete_id=athlete_id, user=user)
    link = _locked_coach_link(session, athlete_id=athlete_id, coach_user_id=coach_user_id)
    if link is None:
        raise NotFoundError("Coach link not found")
    link.integrations_requested_at = None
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
    is_claim = invitation.kind == "coach_invites_athlete" and invitation.athlete_id is not None
    claim_workout_count: int | None = None
    claim_can_manage_integrations: bool | None = None
    if is_claim and athlete is not None:
        claim_workout_count = int(
            session.scalar(
                select(func.count(Workout.workout_id)).where(Workout.athlete_id == athlete.id)
            )
            or 0
        )
        link = session.get(CoachAthlete, (invitation.inviter_user_id, athlete.id))
        claim_can_manage_integrations = bool(link.can_manage_integrations) if link else False
    return {
        "kind": invitation.kind,
        "inviter_name": user_display_name(inviter),
        "inviter_email": inviter.email if inviter else None,
        "athlete_display": None if is_claim else athlete_display_name(athlete),
        "is_claim": is_claim,
        "invitee_email": invitation.invitee_email,
        "expires_at": invitation.expires_at,
        "accepted_at": invitation.accepted_at,
        "declined_at": invitation.declined_at,
        "can_manage_integrations": invitation.can_manage_integrations,
        "claim_workout_count": claim_workout_count,
        "claim_can_manage_integrations": claim_can_manage_integrations,
    }
