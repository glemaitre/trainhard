"""Authentication utilities: password hashing, JWT, workspace access."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from trainhard.common.config import Settings
from trainhard.domain.exceptions import (
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnavailableError,
)
from trainhard.infrastructure.crypto import SecretCryptoError, decrypt
from trainhard.infrastructure.database.models import Athlete, CoachAthlete, User

log = logging.getLogger(__name__)

password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash("dummypassword")

RoleChoice = Literal["athlete", "coach", "both"]
InvitationKind = Literal["coach_invites_athlete", "athlete_invites_coach"]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserSummary(BaseModel):
    id: uuid.UUID
    email: EmailStr
    is_coach: bool
    is_athlete: bool
    owned_athlete_id: uuid.UUID | None = None
    coach_athlete_ids: list[uuid.UUID] = []


class TokenData(BaseModel):
    sub: str | None = None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def generate_invite_token() -> str:
    return secrets.token_urlsafe(32)


def _jwt_settings() -> Settings:
    try:
        return Settings.load(require_jwt_secret=True)
    except RuntimeError as exc:
        raise UnavailableError(str(exc)) from exc


def create_access_token(
    *,
    user_id: uuid.UUID,
    expires_delta: timedelta | None = None,
) -> str:
    settings = _jwt_settings()
    expire = datetime.now(UTC) + (
        expires_delta or timedelta(minutes=settings.jwt_expire_min)
    )
    payload = {"sub": str(user_id), "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> TokenData:
    settings = _jwt_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
    except InvalidTokenError as exc:
        raise UnauthorizedError("Could not validate credentials") from exc
    sub = payload.get("sub")
    if sub is None:
        raise UnauthorizedError("Could not validate credentials")
    return TokenData(sub=str(sub))


def get_user_by_email(session: Session, email: str) -> User | None:
    return session.scalar(select(User).where(User.email == email.lower()))


def get_user_by_id(session: Session, user_id: uuid.UUID) -> User | None:
    return session.get(User, user_id)


def authenticate_user(session: Session, email: str, password: str) -> User | None:
    user = get_user_by_email(session, email.lower())
    if user is None:
        verify_password(password, DUMMY_HASH)
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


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
    owned = session.scalar(
        select(Athlete.id).where(Athlete.owner_user_id == user.id)
    )
    coached = session.scalars(
        select(CoachAthlete.athlete_id).where(CoachAthlete.coach_user_id == user.id)
    ).all()
    return UserSummary(
        id=user.id,
        email=user.email,
        is_coach=user.is_coach,
        is_athlete=user.is_athlete,
        owned_athlete_id=owned,
        coach_athlete_ids=list(coached),
    )


def create_user_with_roles(
    session: Session,
    *,
    email: str,
    password: str,
    role: RoleChoice,
    provision_workspace: bool = True,
) -> User:
    normalized = email.lower().strip()
    if get_user_by_email(session, normalized):
        raise ValueError("Email already registered")
    is_coach, is_athlete = roles_from_choice(role)
    user = User(
        email=normalized,
        hashed_password=get_password_hash(password),
        is_coach=is_coach,
        is_athlete=is_athlete,
    )
    session.add(user)
    session.flush()
    if is_athlete and provision_workspace:
        owned = session.scalar(
            select(Athlete.id).where(Athlete.owner_user_id == user.id)
        )
        if owned is None:
            create_workspace(session, owner_user_id=user.id)
    return user


def accessible_athlete_ids(session: Session, user: User) -> set[uuid.UUID]:
    owned = session.scalar(
        select(Athlete.id).where(Athlete.owner_user_id == user.id)
    )
    coached = session.scalars(
        select(CoachAthlete.athlete_id).where(CoachAthlete.coach_user_id == user.id)
    ).all()
    ids = set(coached)
    if owned is not None:
        ids.add(owned)
    return ids


def require_athlete_access(
    session: Session, athlete_id: uuid.UUID, user: User
) -> Athlete:
    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        raise NotFoundError("Athlete not found")
    if athlete.owner_user_id == user.id:
        return athlete
    link = session.get(CoachAthlete, (user.id, athlete_id))
    if link is not None:
        return athlete
    raise ForbiddenError("No access to this workspace")


def athlete_display_name(ath: Athlete | None) -> str | None:
    if ath is None:
        return None
    parts = [p for p in (ath.first_name, ath.last_name) if p]
    return " ".join(parts) if parts else None


def find_athlete_for_user(session: Session, user: User) -> Athlete | None:
    return session.scalar(select(Athlete).where(Athlete.owner_user_id == user.id))


def coach_can_manage_workspace(session: Session, user: User, athlete_id: uuid.UUID) -> bool:
    athlete = session.get(Athlete, athlete_id)
    if athlete is None:
        return False
    if session.get(CoachAthlete, (user.id, athlete_id)) is not None:
        return True
    # Coach who synced TP data may not yet have a link — allow if no owner yet.
    return athlete.owner_user_id is None and user.is_coach


def resolve_tp_cookie(user: User, secret_key: str) -> str:
    """Return the TrainingPeaks cookie for API calls on behalf of `user`."""
    if not user.tp_cookie_encrypted:
        raise RuntimeError(
            "No TrainingPeaks credentials. Connect your coach cookie at "
            "/coach/profile."
        )
    if not secret_key:
        raise RuntimeError(
            "TRAINHARD_SECRET_KEY is not configured. Generate one and add it to .env."
        )
    try:
        return decrypt(user.tp_cookie_encrypted, secret_key)
    except SecretCryptoError as exc:
        raise RuntimeError(str(exc)) from exc


def mark_tp_cookie_used(session: Session, user: User) -> None:
    """Record that the coach's stored TP cookie was used for a sync."""
    if not user.tp_cookie_encrypted:
        return
    session.execute(
        update(User)
        .where(User.id == user.id)
        .values(tp_cookie_last_used_at=datetime.now(UTC))
    )
