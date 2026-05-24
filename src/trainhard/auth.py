"""Authentication utilities: password hashing, JWT, FastAPI dependencies."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from trainhard.config import Settings
from trainhard.db import session_scope
from trainhard.models import Athlete, CoachAthlete, User

password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash("dummypassword")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")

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
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    sub = payload.get("sub")
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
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
    if is_athlete:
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
        raise HTTPException(status_code=404, detail="Athlete not found")
    if athlete.owner_user_id == user.id:
        return athlete
    link = session.get(CoachAthlete, (user.id, athlete_id))
    if link is not None:
        return athlete
    raise HTTPException(status_code=403, detail="No access to this workspace")


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    token_data = decode_access_token(token)
    try:
        user_id = uuid.UUID(token_data.sub or "")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    with session_scope() as session:
        user = get_user_by_id(session, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        session.expunge(user)
        return user


async def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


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
