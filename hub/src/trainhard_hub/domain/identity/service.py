"""Authentication utilities: OIDC user provisioning, workspace access."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from trainhard_hub.domain.exceptions import (
    ForbiddenError,
    NotFoundError,
)
from trainhard_hub.infrastructure.crypto import SecretCryptoError, decrypt
from trainhard_hub.infrastructure.database.models import Athlete, CoachAthlete, User

log = logging.getLogger(__name__)

RoleChoice = Literal["athlete", "coach", "both"]
InvitationKind = Literal["coach_invites_athlete", "athlete_invites_coach"]


class UserSummary(BaseModel):
    id: uuid.UUID
    # The identity provider owns the address; validating it here would turn an
    # unusual-but-valid domain (dev setups use .local) into a 500 on read.
    email: str
    first_name: str | None
    last_name: str | None
    email_verified: bool
    is_coach: bool
    is_athlete: bool
    owned_athlete_id: uuid.UUID | None = None
    coach_athlete_ids: list[uuid.UUID] = []


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def generate_invite_token() -> str:
    return secrets.token_urlsafe(32)


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == email.lower()))


def get_user_by_id(session: Session, user_id: uuid.UUID) -> User | None:
    return session.get(User, user_id)


def roles_from_choice(role: RoleChoice) -> tuple[bool, bool]:
    if role == "athlete":
        return False, True
    if role == "coach":
        return True, False
    return True, True


def create_workspace(session: Session, *, owner_user_id: uuid.UUID | None = None) -> Athlete:
    athlete = Athlete(owner_user_id=owner_user_id)
    session.add(athlete)
    session.flush()
    return athlete


def user_summary(session: Session, user: User) -> UserSummary:
    owned = session.scalar(select(Athlete.id).where(Athlete.owner_user_id == user.id))
    coached = session.scalars(
        select(CoachAthlete.athlete_id).where(CoachAthlete.coach_user_id == user.id)
    ).all()
    return UserSummary(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        email_verified=user.email_verified,
        is_coach=user.is_coach,
        is_athlete=user.is_athlete,
        owned_athlete_id=owned,
        coach_athlete_ids=list(coached),
    )


def provision_user_from_oidc(
    session: Session,
    *,
    user_id: uuid.UUID,
    email: str,
    first_name: str | None,
    last_name: str | None,
    email_verified: bool,
) -> User:
    normalized = email.lower().strip()
    existing = get_user_by_id(session, user_id)
    if existing is not None:
        if existing.email != normalized:
            clash = get_user_by_email(session, normalized)
            if clash is not None and clash.id != existing.id:
                raise ValueError("Email already registered")
            existing.email = normalized
        existing.first_name = first_name
        existing.last_name = last_name
        existing.email_verified = email_verified
        return existing
    clash = get_user_by_email(session, normalized)
    if clash is not None:
        raise ValueError("Email already registered")
    user = User(
        id=user_id,
        email=normalized,
        first_name=first_name,
        last_name=last_name,
        email_verified=email_verified,
        is_coach=False,
        is_athlete=False,
    )
    session.add(user)
    session.flush()
    return user


def create_user_with_roles(
    session: Session,
    *,
    email: str,
    role: RoleChoice,
    user_id: uuid.UUID | None = None,
    provision_workspace: bool = True,
) -> User:
    normalized = email.lower().strip()
    if get_user_by_email(session, normalized):
        raise ValueError("Email already registered")
    is_coach, is_athlete = roles_from_choice(role)
    user = User(
        id=user_id or uuid.uuid4(),
        email=normalized,
        is_coach=is_coach,
        is_athlete=is_athlete,
    )
    session.add(user)
    session.flush()
    if is_athlete and provision_workspace:
        owned = session.scalar(select(Athlete.id).where(Athlete.owner_user_id == user.id))
        if owned is None:
            create_workspace(session, owner_user_id=user.id)
    return user


def accessible_athlete_ids(session: Session, user: User) -> set[uuid.UUID]:
    owned = session.scalar(select(Athlete.id).where(Athlete.owner_user_id == user.id))
    coached = session.scalars(
        select(CoachAthlete.athlete_id).where(CoachAthlete.coach_user_id == user.id)
    ).all()
    ids = set(coached)
    if owned is not None:
        ids.add(owned)
    return ids


def require_athlete_access(session: Session, athlete_id: uuid.UUID, user: User) -> Athlete:
    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        raise NotFoundError("Athlete not found")
    if athlete.owner_user_id == user.id:
        return athlete
    link = session.get(CoachAthlete, (user.id, athlete_id))
    if link is not None:
        return athlete
    raise ForbiddenError("No access to this workspace")


def _fresh_coach_link(
    session: Session, coach_user_id: uuid.UUID, athlete_id: uuid.UUID
) -> CoachAthlete | None:
    return session.scalar(
        select(CoachAthlete)
        .where(
            CoachAthlete.coach_user_id == coach_user_id,
            CoachAthlete.athlete_id == athlete_id,
        )
        .execution_options(populate_existing=True)
    )


def coach_integration_permissions(
    session: Session, user: User, athlete_ids: set[uuid.UUID]
) -> dict[uuid.UUID, bool]:
    if not athlete_ids:
        return {}
    return dict(
        session.execute(
            select(CoachAthlete.athlete_id, CoachAthlete.can_manage_integrations).where(
                CoachAthlete.coach_user_id == user.id,
                CoachAthlete.athlete_id.in_(athlete_ids),
            )
        ).all()
    )


def integration_permission_from_links(
    athlete: Athlete, user_id: uuid.UUID, links: Mapping[uuid.UUID, bool]
) -> bool:
    if athlete.owner_user_id == user_id:
        return True
    return athlete.id in links and (athlete.owner_user_id is None or links[athlete.id])


def require_integration_access(session: Session, athlete_id: uuid.UUID, user: User) -> Athlete:
    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        raise NotFoundError("Athlete not found")
    if athlete.owner_user_id == user.id:
        return athlete
    link = _fresh_coach_link(session, user.id, athlete_id)
    if link is None:
        raise ForbiddenError("No access to this workspace")
    if integration_permission_from_links(
        athlete, user.id, {athlete.id: link.can_manage_integrations}
    ):
        return athlete
    raise ForbiddenError("Only the athlete or a coach they allow can change integrations")


def integration_permission_state(
    session: Session, athlete: Athlete, user: User
) -> tuple[bool, datetime | None]:
    link = _fresh_coach_link(session, user.id, athlete.id)
    if athlete.owner_user_id == user.id:
        return True, link.integrations_requested_at if link is not None else None
    links = {athlete.id: link.can_manage_integrations} if link is not None else {}
    can_manage = integration_permission_from_links(athlete, user.id, links)
    return can_manage, link.integrations_requested_at if link is not None else None


def athlete_display_name(ath: Athlete | None) -> str | None:
    if ath is None:
        return None
    parts = [p for p in (ath.first_name, ath.last_name) if p]
    return " ".join(parts) if parts else None


def user_display_name(user: User | None) -> str | None:
    if user is None:
        return None
    parts = [p for p in (user.first_name, user.last_name) if p]
    return " ".join(parts) if parts else None


def find_athlete_for_user(session: Session, user: User) -> Athlete | None:
    return session.scalar(select(Athlete).where(Athlete.owner_user_id == user.id))


def coach_can_manage_workspace(session: Session, user: User, athlete_id: uuid.UUID) -> bool:
    if session.get(Athlete, athlete_id) is None:
        return False
    return session.get(CoachAthlete, (user.id, athlete_id)) is not None


async def fetch_tp_roster(client: Any) -> list[dict[str, Any]]:
    """Return the caller's own TrainingPeaks roster."""
    athletes = await client.list_athletes()
    roster = [
        athlete
        for athlete in athletes
        if isinstance(athlete, dict) and int(athlete.get("athleteId", -1)) > 0
    ]
    if roster:
        return roster
    # shortcut: athlete-account payload assumed, not yet checked against a real account (#153); confirm or fix when #153 runs.  # noqa: E501
    user = await client.get_user()
    user_id = user.get("userId") or user.get("id")
    if user_id is None:
        return []
    return [
        {
            "athleteId": int(user_id),
            "firstName": user.get("firstName"),
            "lastName": user.get("lastName"),
            "email": user.get("email"),
        }
    ]


def resolve_tp_cookie(user: User, secret_key: str) -> str:
    """Return the TrainingPeaks cookie for API calls on behalf of `user`."""
    if not user.tp_cookie_encrypted:
        raise RuntimeError(
            "No TrainingPeaks credentials. Store your TrainingPeaks cookie in settings."
        )
    if not secret_key:
        raise RuntimeError(
            "TRAINHARD__ENCRYPTION__KEY is not configured. Add it to hub/config.toml."
        )
    try:
        return decrypt(user.tp_cookie_encrypted, secret_key)
    except SecretCryptoError as exc:
        raise RuntimeError(str(exc)) from exc


def mark_tp_cookie_used(session: Session, user: User) -> None:
    """Record that the user's stored TrainingPeaks cookie was used."""
    if not user.tp_cookie_encrypted:
        return
    session.execute(
        update(User).where(User.id == user.id).values(tp_cookie_last_used_at=datetime.now(UTC))
    )


def mark_tp_cookie_used_by_id(user_id: uuid.UUID) -> None:
    """Record cookie use from a process-owned sync, outside the request transaction."""
    from trainhard_hub.infrastructure.database.session import session_scope

    with session_scope() as session:
        user = session.get(User, user_id)
        if user is not None:
            mark_tp_cookie_used(session, user)


def mark_tp_cookie_rejected(session: Session, user: User) -> None:
    """Record that TrainingPeaks rejected the user's stored cookie."""
    if not user.tp_cookie_encrypted:
        return
    user.tp_cookie_rejected_at = datetime.now(UTC)
    session.flush()


def mark_tp_cookie_rejected_by_id(user_id: uuid.UUID) -> None:
    """Record a rejected cookie from a process-owned sync."""
    from trainhard_hub.infrastructure.database.session import session_scope

    with session_scope() as session:
        user = session.get(User, user_id)
        if user is not None:
            mark_tp_cookie_rejected(session, user)
