from datetime import timedelta
from typing import Optional
from uuid import UUID

import jwt
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import DEFAULT_INITIAL_ADMIN_PASSWORD, get_settings
from app.core.logging import get_logger
from app.core.security import (
    create_jwt_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import TokenResponse, UserOut


def authenticate_user(db: Session, username_or_email: str, password: str) -> User:
    identifier = username_or_email.strip().lower()
    stmt = select(User).where(
        or_(User.email == identifier, User.username == identifier)
    )
    user = db.execute(stmt).scalar_one_or_none()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled.",
        )
    return user


def issue_user_tokens(user: User) -> tuple[TokenResponse, str]:
    settings = get_settings()
    access_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    access_token = create_jwt_token(
        subject=str(user.id),
        role=user.role.value,
        token_type="access",
        expires_delta=access_delta,
    )
    refresh_token = create_jwt_token(
        subject=str(user.id),
        role=user.role.value,
        token_type="refresh",
        expires_delta=refresh_delta,
    )
    token_response = TokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )
    return token_response, refresh_token


def refresh_user_tokens(db: Session, refresh_token: str) -> tuple[TokenResponse, str]:
    try:
        payload = decode_jwt_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token payload.",
        )

    user = db.get(User, UUID(user_id))
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or inactive.",
        )
    return issue_user_tokens(user)


logger = get_logger("printmate.auth")


def ensure_initial_admin(db: Session) -> Optional[User]:
    settings = get_settings()
    existing_admin = db.execute(
        select(User).where(User.role == UserRole.ADMIN)
    ).scalar_one_or_none()
    if existing_admin:
        return None

    password = settings.INITIAL_ADMIN_PASSWORD
    if (
        len(password) < 12
        or password.strip().lower() == DEFAULT_INITIAL_ADMIN_PASSWORD.lower()
    ):
        logger.warning(
            "Skipping automatic admin seeding: INITIAL_ADMIN_PASSWORD must be at least 12 characters and not the default."
        )
        return None

    admin_user = User(
        email=settings.INITIAL_ADMIN_EMAIL.strip().lower(),
        username="admin",
        password_hash=hash_password(password),
        full_name=settings.INITIAL_ADMIN_NAME,
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add(admin_user)
    db.commit()
    db.refresh(admin_user)
    return admin_user
