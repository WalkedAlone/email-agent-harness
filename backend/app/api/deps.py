"""FastAPI dependencies for authentication and authorization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_jwt
from app.db.session import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)
PRIVILEGED_ROLES = {"admin", "compliance_officer", "legal_officer", "system_admin"}


@dataclass
class AuthContext:
    user: User
    payload: dict[str, Any]

    @property
    def token_type(self) -> str:
        return str(self.payload.get("type", ""))

    @property
    def stage(self) -> str | None:
        stage = self.payload.get("stage")
        return str(stage) if stage else None


def get_client_ip(request: Request) -> str | None:
    if request.client:
        return request.client.host
    return None


def _decode_credentials(
    credentials: HTTPAuthorizationCredentials | None,
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing or invalid authorization header.", code="missing_token")
    try:
        return decode_jwt(credentials.credentials)
    except ValueError as exc:
        raise AuthenticationError("Invalid or expired token.", code="invalid_token") from exc


def get_access_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    payload = _decode_credentials(credentials)
    if payload.get("type") != "access":
        raise AuthenticationError("Access token required.", code="invalid_token_type")
    return payload


def get_current_user(
    payload: dict[str, Any] = Depends(get_access_payload),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise AuthenticationError("Account is unavailable.", code="account_unavailable")
    if user.role in PRIVILEGED_ROLES and not user.mfa_enabled:
        raise AuthorizationError(
            "Privileged accounts must enable MFA before using the API.",
            code="mfa_required",
        )
    return user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AuthorizationError("Administrator role required.", code="admin_required")
    if not user.mfa_enabled:
        raise AuthorizationError("MFA is required for administrators.", code="mfa_required")
    return user


def get_compliance_user(user: User = Depends(get_current_user)) -> User:
    if user.role != "compliance_officer":
        raise AuthorizationError(
            "Compliance officer role required.", code="compliance_officer_required"
        )
    return user


def get_legal_user(user: User = Depends(get_current_user)) -> User:
    if user.role != "legal_officer":
        raise AuthorizationError("Legal officer role required.", code="legal_officer_required")
    return user


def get_flexible_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    payload = _decode_credentials(credentials)
    token_type = payload.get("type")
    if token_type not in {"access", "onboarding"}:
        raise AuthenticationError("Access or onboarding token required.", code="invalid_token_type")
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise AuthenticationError("Account is unavailable.", code="account_unavailable")
    return AuthContext(user=user, payload=payload)
