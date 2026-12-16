"""Authentication, token, MFA and invitation business logic."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.exceptions import AppError, AuthenticationError, ConflictError, NotFoundError
from app.core.security import (
    build_totp_uri,
    create_jwt,
    decode_jwt,
    generate_opaque_token,
    generate_totp_secret,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
    verify_totp,
)
from app.core.time import ensure_utc, utc_now
from app.models.auth import Invite, RefreshToken
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.bootstrap_service import complete_bootstrap
from app.services.security_policy_service import get_security_policy
from app.services.user_service import (
    create_user,
    find_user_by_email,
    find_user_by_identifier,
    normalize_email,
    revoke_user_refresh_tokens,
)

PRIVILEGED_ROLES = {"admin", "compliance_officer", "legal_officer", "system_admin"}


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int


def _request_meta(request: Any | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    ip = getattr(getattr(request, "client", None), "host", None)
    headers = getattr(request, "headers", {}) or {}
    user_agent = headers.get("user-agent") if hasattr(headers, "get") else None
    return ip, user_agent


def issue_tokens(db: Session, user: User, request: Any | None = None) -> IssuedTokens:
    settings = get_settings()
    policy = get_security_policy(db)
    now = utc_now()
    refresh_token = generate_opaque_token()
    expires_at = now + timedelta(hours=settings.refresh_token_hours)
    max_expiry = now + timedelta(hours=int(policy.get("max_session_hours", settings.max_session_hours)))
    if expires_at > max_expiry:
        expires_at = max_expiry
    ip, user_agent = _request_meta(request)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=expires_at,
            session_started_at=now,
            last_used_at=now,
            ip_address=ip,
            user_agent=user_agent,
        )
    )
    access_token = create_jwt(user.id, token_type="access", extra={"role": user.role})
    db.flush()
    return IssuedTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_minutes * 60,
    )


def issue_onboarding_token(user: User, stage: str) -> str:
    settings = get_settings()
    return create_jwt(
        user.id,
        token_type="onboarding",
        extra={"role": user.role, "stage": stage},
        expires_delta=timedelta(minutes=settings.access_token_minutes),
    )


def issue_mfa_challenge_token(user: User) -> str:
    settings = get_settings()
    return create_jwt(
        user.id,
        token_type="mfa_challenge",
        extra={"role": user.role},
        expires_delta=timedelta(minutes=settings.challenge_token_minutes),
    )


def authenticate_password(db: Session, identifier: str, password: str) -> User:
    settings = get_settings()
    user = find_user_by_identifier(db, identifier)
    if user is None:
        # Perform a dummy hash verification to reduce user enumeration timing signals.
        verify_password(password, "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAA")
        raise AuthenticationError("Invalid username or password.", code="invalid_credentials")
    if not user.is_active:
        raise AuthenticationError("Account is disabled.", code="account_disabled")

    now = utc_now()
    if user.locked_until is not None:
        locked_until = ensure_utc(user.locked_until)
        if locked_until > now:
            raise AppError(
                "account_locked",
                "Too many failed login attempts. Try again later.",
                status_code=423,
                details={"locked_until": locked_until.isoformat()},
            )
        user.locked_until = None
        user.failed_login_attempts = 0

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.login_max_attempts:
            user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
        record_audit(
            db,
            "auth.login_failed",
            actor=user,
            resource_type="user",
            resource_id=user.id,
            ip_address=_request_meta(None)[0],
        )
        db.commit()
        raise AuthenticationError("Invalid username or password.", code="invalid_credentials")

    if (
        user.bootstrap_credential
        and user.bootstrap_password_expires_at is not None
        and ensure_utc(user.bootstrap_password_expires_at) <= now
    ):
        raise AppError(
            "bootstrap_expired",
            "Initial administrator credential has expired. Run the local reset command.",
            status_code=403,
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    return user


def login(db: Session, identifier: str, password: str, request: Any | None = None) -> dict[str, Any]:
    """Authenticate and return a login response dictionary.

    Enforces onboarding stages for the bootstrap administrator and returns MFA
    challenges for accounts with MFA enabled.
    """
    user = authenticate_password(db, identifier, password)
    ip, _ = _request_meta(request)
    record_audit(db, "auth.login_success", actor=user, resource_type="user", resource_id=user.id, ip_address=ip)

    if user.must_change_password:
        token = issue_onboarding_token(user, "change_password")
        db.commit()
        return {
            "authenticated": False,
            "onboarding_required": True,
            "next_step": "change_password",
            "onboarding_token": token,
            "mfa_required": False,
        }

    security_policy = get_security_policy(db)
    must_setup_mfa = (
        (user.role in PRIVILEGED_ROLES and not user.mfa_enabled)
        or (security_policy.get("require_mfa_for_employees") and not user.mfa_enabled)
    )
    if must_setup_mfa:
        token = issue_onboarding_token(user, "mfa_setup")
        db.commit()
        return {
            "authenticated": False,
            "onboarding_required": True,
            "next_step": "mfa_setup",
            "onboarding_token": token,
            "mfa_required": False,
        }

    if user.mfa_enabled:
        challenge = issue_mfa_challenge_token(user)
        db.commit()
        return {
            "authenticated": False,
            "mfa_required": True,
            "challenge_token": challenge,
            "next_step": "mfa_verify",
        }

    tokens = issue_tokens(db, user, request)
    db.commit()
    return {
        "authenticated": True,
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "expires_in": tokens.expires_in,
    }


def change_password(
    db: Session,
    user: User,
    current_password: str,
    new_password: str,
) -> dict[str, Any]:
    if not verify_password(current_password, user.password_hash):
        raise AuthenticationError("Current password is incorrect.", code="invalid_current_password")
    if current_password == new_password:
        raise AppError("password_reuse", "New password must be different from the current password.", status_code=400)
    try:
        validate_password_strength(new_password, username=user.username, email=user.email)
    except ValueError as exc:
        raise AppError("weak_password", str(exc), status_code=400) from exc
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.bootstrap_password_expires_at = None
    revoke_user_refresh_tokens(db, user.id)
    record_audit(
        db,
        "auth.password_changed",
        actor=user,
        resource_type="user",
        resource_id=user.id,
    )
    response: dict[str, Any] = {"changed": True, "next_step": None, "onboarding_token": None}
    if user.role == "admin" and not user.mfa_enabled:
        response["next_step"] = "mfa_setup"
        response["onboarding_token"] = issue_onboarding_token(user, "mfa_setup")
    db.commit()
    return response


def setup_mfa(db: Session, user: User) -> dict[str, str]:
    settings = get_settings()
    secret = generate_totp_secret()
    user.mfa_secret_encrypted = encrypt_secret(secret)
    db.commit()
    return {
        "secret": secret,
        "otpauth_uri": build_totp_uri(secret, user.email, settings.mfa_issuer),
        "issuer": settings.mfa_issuer,
    }


def enable_mfa(db: Session, user: User, code: str) -> None:
    if not user.mfa_secret_encrypted:
        raise AppError("mfa_not_configured", "Run MFA setup before enabling it.", status_code=400)
    secret = decrypt_secret(user.mfa_secret_encrypted)
    if not verify_totp(secret, code):
        raise AppError("invalid_mfa_code", "Invalid authenticator code.", status_code=400)
    user.mfa_enabled = True
    if user.bootstrap_credential or user.role == "admin":
        complete_bootstrap(db, user)
    else:
        record_audit(db, "auth.mfa_enabled", actor=user, resource_type="user", resource_id=user.id)
    db.commit()


def verify_mfa_challenge(
    db: Session,
    challenge_token: str,
    code: str,
    request: Any | None = None,
) -> dict[str, Any]:
    try:
        payload = decode_jwt(challenge_token)
    except ValueError as exc:
        raise AuthenticationError("Invalid or expired MFA challenge.", code="invalid_challenge") from exc
    if payload.get("type") != "mfa_challenge":
        raise AuthenticationError("Invalid MFA challenge type.", code="invalid_challenge")
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active or not user.mfa_enabled:
        raise AuthenticationError("Account is not available.", code="account_unavailable")
    if not user.mfa_secret_encrypted:
        raise AppError("mfa_not_configured", "MFA is not configured for this account.", status_code=400)
    if not verify_totp(decrypt_secret(user.mfa_secret_encrypted), code):
        raise AppError("invalid_mfa_code", "Invalid authenticator code.", status_code=400)
    tokens = issue_tokens(db, user, request)
    user.last_login_at = utc_now()
    record_audit(db, "auth.mfa_verified", actor=user, resource_type="user", resource_id=user.id)
    db.commit()
    return {
        "authenticated": True,
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "expires_in": tokens.expires_in,
    }


def rotate_refresh_token(
    db: Session,
    raw_token: str,
    request: Any | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    now = utc_now()
    token_row = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(raw_token),
            RefreshToken.revoked_at.is_(None),
        )
    )
    if token_row is None:
        raise AuthenticationError("Invalid refresh token.", code="invalid_refresh_token")
    if ensure_utc(token_row.expires_at) <= now:
        token_row.revoked_at = now
        db.commit()
        raise AuthenticationError("Refresh token expired.", code="refresh_token_expired")

    user = db.get(User, token_row.user_id)
    if user is None or not user.is_active:
        token_row.revoked_at = now
        db.commit()
        raise AuthenticationError("Account is unavailable.", code="account_unavailable")
    security_policy = get_security_policy(db)
    idle_minutes = int(
        security_policy.get("admin_session_idle_minutes", settings.admin_refresh_idle_minutes)
        if user.role == "admin"
        else security_policy.get("session_idle_minutes", settings.refresh_idle_minutes)
    )
    max_hours = int(security_policy.get("max_session_hours", settings.max_session_hours))
    if now - ensure_utc(token_row.last_used_at) > timedelta(minutes=idle_minutes):
        token_row.revoked_at = now
        db.commit()
        raise AuthenticationError("Session idle timeout exceeded.", code="session_idle_timeout")
    if now - ensure_utc(token_row.session_started_at) > timedelta(hours=max_hours):
        token_row.revoked_at = now
        db.commit()
        raise AuthenticationError("Maximum session duration exceeded.", code="session_expired")

    token_row.revoked_at = now
    new_refresh = generate_opaque_token()
    expires_at = now + timedelta(hours=settings.refresh_token_hours)
    max_expiry = ensure_utc(token_row.session_started_at) + timedelta(hours=max_hours)
    if expires_at > max_expiry:
        expires_at = max_expiry
    ip, user_agent = _request_meta(request)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(new_refresh),
            expires_at=expires_at,
            session_started_at=ensure_utc(token_row.session_started_at),
            last_used_at=now,
            ip_address=ip,
            user_agent=user_agent,
        )
    )
    access_token = create_jwt(user.id, token_type="access", extra={"role": user.role})
    db.commit()
    return {
        "authenticated": True,
        "access_token": access_token,
        "refresh_token": new_refresh,
        "expires_in": settings.access_token_minutes * 60,
    }


def revoke_refresh_token(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    token_row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    if token_row is not None and token_row.revoked_at is None:
        token_row.revoked_at = utc_now()
        db.commit()


# ------------------------------------------------------------------ invites


def create_invite(db: Session, actor: User, email: str, role: str = "employee") -> tuple[Invite, str]:
    settings = get_settings()
    if role not in {
        "employee",
        "admin",
        "compliance_officer",
        "legal_officer",
        "system_admin",
    }:
        raise AppError(
            "invalid_role",
            "Role must be employee, admin, compliance_officer, legal_officer or system_admin.",
            status_code=400,
        )
    email = normalize_email(email)
    if find_user_by_email(db, email) is not None:
        raise ConflictError("A user with this email already exists.", code="email_exists")
    raw_token = generate_opaque_token(32)
    invite = Invite(
        email=email,
        role=role,
        token_hash=hash_token(raw_token),
        invited_by_id=actor.id,
        expires_at=utc_now() + timedelta(hours=settings.invite_ttl_hours),
    )
    db.add(invite)
    db.flush()
    record_audit(
        db,
        "admin.invite_created",
        actor=actor,
        resource_type="invite",
        resource_id=invite.id,
        details={"email": email, "role": role},
    )
    db.commit()
    return invite, raw_token


def accept_invite(
    db: Session,
    *,
    token: str,
    full_name: str,
    password: str,
    locale: str = "zh-CN",
) -> User:
    now = utc_now()
    invite = db.scalar(select(Invite).where(Invite.token_hash == hash_token(token)))
    if invite is None:
        raise NotFoundError("Invitation not found or invalid.", code="invite_not_found")
    if invite.revoked_at is not None:
        raise AppError("invite_revoked", "Invitation has been revoked.", status_code=400)
    if invite.accepted_at is not None:
        raise AppError("invite_used", "Invitation has already been used.", status_code=400)
    if ensure_utc(invite.expires_at) <= now:
        raise AppError("invite_expired", "Invitation has expired.", status_code=400)
    if find_user_by_email(db, invite.email) is not None:
        raise ConflictError("A user with this email already exists.", code="email_exists")
    username = invite.email.split("@", 1)[0]
    base_username = username
    counter = 1
    from app.services.user_service import find_user_by_username

    while find_user_by_username(db, username) is not None:
        username = f"{base_username}{counter}"
        counter += 1
    try:
        user = create_user(
            db,
            email=invite.email,
            username=username,
            full_name=full_name,
            password=password,
            role=invite.role,
            locale=locale,
        )
    except ValueError as exc:
        raise AppError("weak_password", str(exc), status_code=400) from exc
    invite.accepted_at = now
    record_audit(
        db,
        "auth.invite_accepted",
        actor=user,
        resource_type="invite",
        resource_id=invite.id,
        details={"email": user.email, "role": user.role},
    )
    db.commit()
    return user
