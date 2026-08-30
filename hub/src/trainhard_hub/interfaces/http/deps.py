"""FastAPI dependencies: session, settings, storage, current user."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from trainhard_hub.common.config import Settings
from trainhard_hub.domain.exceptions import DomainError, UnauthorizedError
from trainhard_hub.domain.identity.service import get_user_by_id
from trainhard_hub.infrastructure.auth.token_handlers import resolve_request_user_id
from trainhard_hub.infrastructure.database.models import User
from trainhard_hub.infrastructure.database.session import session_scope
from trainhard_hub.infrastructure.storage import FitFileStorage
from trainhard_hub.infrastructure.storage import get_fit_storage as _fit_storage


def get_settings() -> Settings:
    return Settings.load()


def get_session() -> Iterator[Session]:
    with session_scope() as session:
        yield session


def get_fit_storage() -> FitFileStorage:
    return _fit_storage()


def get_current_user(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    try:
        user_id = resolve_request_user_id(request, session, settings)
    except (UnauthorizedError, DomainError) as exc:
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
