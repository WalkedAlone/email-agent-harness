"""Enterprise admin API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_admin_user, get_client_ip
from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.core.time import utc_now
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.auth import Invite
from app.models.user import User
from app.schemas.admin import (
    AuditLogResponse,
    InviteCreatedResponse,
    InviteCreateRequest,
    InviteResponse,
    SystemStatusResponse,
    UserAdminResponse,
    UserUpdateRequest,
)
from app.services import auth_service
from app.services.audit_service import record_audit
from app.services.bootstrap_service import is_bootstrap_completed
from app.services.user_service import count_users

router = APIRouter(prefix="/admin", tags=["admin"])


def _invite_response(invite: Invite) -> InviteResponse:
    return InviteResponse(
        id=invite.id,
        email=invite.email,
        role=invite.role,
        expires_at=invite.expires_at,
        accepted_at=invite.accepted_at,
        revoked_at=invite.revoked_at,
        created_at=invite.created_at,
    )


def _user_response(user: User) -> UserAdminResponse:
    return UserAdminResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        locale=user.locale,
        mfa_enabled=user.mfa_enabled,
        must_change_password=user.must_change_password,
        bootstrap_credential=user.bootstrap_credential,
        locked_until=user.locked_until,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/invites", response_model=InviteCreatedResponse, status_code=201)
def create_invite(
    body: InviteCreateRequest,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> InviteCreatedResponse:
    invite, raw_token = auth_service.create_invite(db, admin, body.email, body.role)
    base = _invite_response(invite)
    return InviteCreatedResponse(
        **base.model_dump(),
        token=raw_token,
        invite_url=f"/accept-invite?token={raw_token}",
    )


@router.get("/invites", response_model=list[InviteResponse])
def list_invites(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[InviteResponse]:
    invites = db.scalars(select(Invite).order_by(Invite.created_at.desc())).all()
    return [_invite_response(invite) for invite in invites]


@router.delete("/invites/{invite_id}", response_model=InviteResponse)
def revoke_invite(
    invite_id: str,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> InviteResponse:
    invite = db.get(Invite, invite_id)
    if invite is None:
        raise NotFoundError("Invitation not found.", code="invite_not_found")
    if invite.accepted_at is not None:
        raise AppError("invite_used", "Accepted invitations cannot be revoked.", status_code=400)
    if invite.revoked_at is None:
        invite.revoked_at = utc_now()
    record_audit(
        db,
        "admin.invite_revoked",
        actor=admin,
        resource_type="invite",
        resource_id=invite.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _invite_response(invite)


@router.get("/users", response_model=list[UserAdminResponse])
def list_users(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[UserAdminResponse]:
    users = db.scalars(select(User).order_by(User.created_at.asc())).all()
    return [_user_response(user) for user in users]


@router.patch("/users/{user_id}", response_model=UserAdminResponse)
def update_user(
    user_id: str,
    body: UserUpdateRequest,
    request: Request,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> UserAdminResponse:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.", code="user_not_found")
    changes = body.model_dump(exclude_unset=True)
    if user.id == admin.id:
        if changes.get("is_active") is False:
            raise AppError("cannot_disable_self", "You cannot disable your own account.", status_code=400)
        if changes.get("role") == "employee":
            raise AppError("cannot_demote_self", "You cannot remove your own admin role.", status_code=400)
    for key, value in changes.items():
        if value is not None:
            setattr(user, key, value)
    record_audit(
        db,
        "admin.user_updated",
        actor=admin,
        resource_type="user",
        resource_id=user.id,
        details={"changes": changes},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _user_response(user)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    entries = db.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    ).all()
    return [
        AuditLogResponse(
            id=entry.id,
            actor_user_id=entry.actor_user_id,
            actor_email=entry.actor_email,
            action=entry.action,
            resource_type=entry.resource_type,
            resource_id=entry.resource_id,
            details=entry.details,
            ip_address=entry.ip_address,
            request_id=entry.request_id,
            created_at=entry.created_at,
        )
        for entry in entries
    ]


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> SystemStatusResponse:
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        database_ok = True
    except Exception:
        database_ok = False
    return SystemStatusResponse(
        app_name=settings.app_name,
        app_env=settings.app_env,
        version=settings.app_version,
        bootstrap_completed=is_bootstrap_completed(db),
        database_ok=database_ok,
        user_count=count_users(db),
    )
