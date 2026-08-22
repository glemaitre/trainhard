"""FastAPI dependencies: session, settings, storage, current user."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from trainhard.common.config import Settings
from trainhard.domain.exceptions import DomainError, UnauthorizedError
from trainhard.domain.identity.service import decode_access_token, get_user_by_id
from trainhard.infrastructure.database.models import User
from trainhard.infrastructure.database.session import session_scope
from trainhard.infrastructure.storage import FitFileStorage
from trainhard.infrastructure.storage import get_fit_storage as _fit_storage

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")


def get_settings() -> Settings:
    return Settings.load()


def get_session() -> Iterator[Session]:
    with session_scope() as session:
        yield session


def get_fit_storage() -> FitFileStorage:
    return _fit_storage()


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    try:
        token_data = decode_access_token(token)
        user_id = uuid.UUID(token_data.sub or "")
    except (UnauthorizedError, DomainError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    user = get_user_by_id(session, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    session.expunge(user)
    return user


def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user
