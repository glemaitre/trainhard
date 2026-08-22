"""Authentication routes: register and token."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from trainhard.domain.identity.service import (
    RoleChoice,
    Token,
    UserSummary,
    authenticate_user,
    create_access_token,
    create_user_with_roles,
    user_summary,
)
from trainhard.interfaces.http.deps import get_session

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    role: RoleChoice = "athlete"


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


@router.post("/register", response_model=AuthResponse)
def register(
    body: RegisterIn,
    session: Annotated[Session, Depends(get_session)],
) -> AuthResponse:
    try:
        user = create_user_with_roles(
            session,
            email=body.email,
            password=body.password,
            role=body.role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    summary = user_summary(session, user)
    token = create_access_token(user_id=user.id)
    return AuthResponse(access_token=token, user=summary)


@router.post("/token", response_model=Token)
def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: Annotated[Session, Depends(get_session)],
) -> Token:
    user = authenticate_user(session, form_data.username, form_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    token = create_access_token(user_id=user.id)
    return Token(access_token=token)
