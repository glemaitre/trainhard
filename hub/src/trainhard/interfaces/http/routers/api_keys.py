"""API key management for the current user."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trainhard.domain.identity.api_keys import create_api_key, list_api_keys, revoke_api_key
from trainhard.infrastructure.database.models import User
from trainhard.interfaces.http.deps import get_current_active_user, get_session

router = APIRouter(prefix="/api/users/me/api-keys", tags=["api-keys"])


class ApiKeyCreateIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    expires_at: datetime | None = None


class ApiKeyOut(BaseModel):
    id: int
    name: str | None
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None


class ApiKeyCreatedOut(ApiKeyOut):
    api_key: str


@router.get("", response_model=list[ApiKeyOut])
def list_my_api_keys(
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> list[ApiKeyOut]:
    rows = list_api_keys(session, current_user.id)
    return [
        ApiKeyOut(
            id=row.id,
            name=row.name,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
            expires_at=row.expires_at,
        )
        for row in rows
    ]


@router.post("", response_model=ApiKeyCreatedOut)
def create_my_api_key(
    body: ApiKeyCreateIn,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> ApiKeyCreatedOut:
    user = session.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        row, cleartext = create_api_key(
            session, user, name=body.name, expires_at=body.expires_at
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ApiKeyCreatedOut(
        id=row.id,
        name=row.name,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        expires_at=row.expires_at,
        api_key=cleartext,
    )


@router.delete("/{key_id}", status_code=204)
def delete_my_api_key(
    key_id: int,
    current_user: Annotated[User, Depends(get_current_active_user)],
    session: Annotated[Session, Depends(get_session)],
) -> None:
    revoke_api_key(session, current_user.id, key_id)
