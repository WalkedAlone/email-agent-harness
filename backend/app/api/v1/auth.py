"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_client_ip, get_current_user, get_flexible_auth
from app.core.config import get_settings
from app.core.exceptions import AppError, AuthenticationError
from app.core.rate_limit import login_rate_limiter
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AcceptInviteRequest,
    AcceptInviteResponse,
    ChangePasswordRequest,
    ChangePasswordResponse,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    MfaEnableRequest,
    MfaSetupResponse,
    MfaVerifyRequest,
    RefreshRequest,
    UserSelfResponse,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_response(user: User) -> UserSelfResponse:
    return UserSelfResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        locale=user.locale,
        mfa_enabled=user.mfa_enabled,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LoginResponse:
    settings = get_settings()
    client_ip = get_client_ip(request) or "unknown"
    if not login_rate_limiter.allow(
        f"login:{client_ip}", settings.login_rate_limit_per_minute, window_seconds=60
    ):
        raise AppError(
            "rate_limited",
            "Too many login attempts. Please try again later.",
            status_code=429,
        )
    result = auth_service.login(db, body.identifier, body.password, request)
    return LoginResponse(**result)


@router.post("/change-password", response_model=ChangePasswordResponse)
def change_password(
    body: ChangePasswordRequest,
    auth: AuthContext = Depends(get_flexible_auth),
    db: Session = Depends(get_db),
) -> ChangePasswordResponse:
    if auth.token_type == "onboarding" and auth.stage != "change_password":
        raise AuthenticationError("Password change is not the current onboarding step.", code="invalid_stage")
    result = auth_service.change_password(
        db, auth.user, body.current_password, body.new_password
    )
    return ChangePasswordResponse(**result)


@router.post("/mfa/setup", response_model=MfaSetupResponse)
def mfa_setup(
    auth: AuthContext = Depends(get_flexible_auth),
    db: Session = Depends(get_db),
) -> MfaSetupResponse:
    if auth.token_type == "onboarding" and auth.stage != "mfa_setup":
        raise AuthenticationError("MFA setup is not the current onboarding step.", code="invalid_stage")
    result = auth_service.setup_mfa(db, auth.user)
    return MfaSetupResponse(**result)


@router.post("/mfa/enable", response_model=LoginResponse)
def mfa_enable(
    body: MfaEnableRequest,
    request: Request,
    auth: AuthContext = Depends(get_flexible_auth),
    db: Session = Depends(get_db),
) -> LoginResponse:
    if auth.token_type == "onboarding" and auth.stage != "mfa_setup":
        raise AuthenticationError("MFA setup is not the current onboarding step.", code="invalid_stage")
    auth_service.enable_mfa(db, auth.user, body.code)
    tokens = auth_service.issue_tokens(db, auth.user, request)
    db.commit()
    return LoginResponse(
        authenticated=True,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
    )


@router.post("/mfa/verify", response_model=LoginResponse)
def mfa_verify(
    body: MfaVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LoginResponse:
    result = auth_service.verify_mfa_challenge(db, body.challenge_token, body.code, request)
    return LoginResponse(**result)


@router.post("/refresh", response_model=LoginResponse)
def refresh(
    body: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LoginResponse:
    result = auth_service.rotate_refresh_token(db, body.refresh_token, request)
    return LoginResponse(**result)


@router.post("/logout", response_model=MessageResponse)
def logout(
    body: LogoutRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:
    auth_service.revoke_refresh_token(db, body.refresh_token)
    return MessageResponse(message="Logged out.")


@router.get("/me", response_model=UserSelfResponse)
def me(user: User = Depends(get_current_user)) -> UserSelfResponse:
    return _user_response(user)


@router.post("/accept-invite", response_model=AcceptInviteResponse)
def accept_invite(
    body: AcceptInviteRequest,
    db: Session = Depends(get_db),
) -> AcceptInviteResponse:
    user = auth_service.accept_invite(
        db,
        token=body.token,
        full_name=body.full_name,
        password=body.password,
        locale=body.locale,
    )
    return AcceptInviteResponse(
        accepted=True,
        user_id=user.id,
        email=user.email,
        username=user.username,
    )
