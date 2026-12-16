"""Admin API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class InviteCreateRequest(BaseModel):
    email: EmailStr
    role: str = "employee"


class InviteResponse(BaseModel):
    id: str
    email: str
    role: str
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class InviteCreatedResponse(InviteResponse):
    token: str
    invite_url: str


class UserAdminResponse(BaseModel):
    id: str
    email: str
    username: str
    full_name: str
    role: str
    is_active: bool
    locale: str
    mfa_enabled: bool
    must_change_password: bool
    bootstrap_credential: bool
    locked_until: datetime | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class UserUpdateRequest(BaseModel):
    is_active: bool | None = None
    role: str | None = Field(default=None, pattern="^(admin|employee)$")
    full_name: str | None = Field(default=None, max_length=200)
    locale: str | None = Field(default=None, max_length=16)


class AuditLogResponse(BaseModel):
    id: str
    actor_user_id: str | None = None
    actor_email: str | None = None
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, Any] | None = None
    ip_address: str | None = None
    request_id: str | None = None
    created_at: datetime


class SystemStatusResponse(BaseModel):
    app_name: str
    app_env: str
    version: str
    bootstrap_completed: bool
    database_ok: bool
    user_count: int
