"""User lookup and lifecycle helpers."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, validate_password_strength
from app.core.time import utc_now
from app.models.auth import RefreshToken
from app.models.user import User


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_user_by_identifier(db: Session, identifier: str) -> User | None:
    value = identifier.strip()
    stmt = select(User).where(
        (func.lower(User.email) == value.lower()) | (func.lower(User.username) == value.lower())
    )
    return db.scalar(stmt)


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def find_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.lower()))


def count_users(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(User)) or 0)


def count_admins(db: Session) -> int:
    return int(
        db.scalar(select(func.count()).select_from(User).where(User.role == "admin")) or 0
    )


def create_user(
    db: Session,
    *,
    email: str,
    username: str,
    full_name: str,
    password: str,
    role: str = "employee",
    locale: str = "zh-CN",
    must_change_password: bool = False,
    bootstrap_credential: bool = False,
    bootstrap_expires_at: datetime | None = None,
    mfa_enabled: bool = False,
    mfa_secret_encrypted: str | None = None,
) -> User:
    validate_password_strength(password, username=username, email=email)
    user = User(
        email=normalize_email(email),
        username=username.strip(),
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=role,
        locale=locale,
        must_change_password=must_change_password,
        bootstrap_credential=bootstrap_credential,
        bootstrap_password_expires_at=bootstrap_expires_at,
        mfa_enabled=mfa_enabled,
        mfa_secret_encrypted=mfa_secret_encrypted,
    )
    db.add(user)
    db.flush()
    return user


def revoke_user_refresh_tokens(db: Session, user_id: str) -> None:
    now = utc_now()
    tokens = db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
        )
    ).all()
    for token in tokens:
        token.revoked_at = now
