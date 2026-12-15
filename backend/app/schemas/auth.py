"""Authentication request/response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    authenticated: bool = False
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    onboarding_required: bool = False
    next_step: str | None = None
    onboarding_token: str | None = None
    mfa_required: bool = False
    challenge_token: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class ChangePasswordResponse(BaseModel):
    changed: bool = True
    next_step: str | None = None
    onboarding_token: str | None = None


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str
    issuer: str


class MfaCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class MfaEnableRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class MfaVerifyRequest(BaseModel):
    challenge_token: str
    code: str = Field(min_length=6, max_length=12)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class UserSelfResponse(BaseModel):
    id: str
    email: str
    username: str
    full_name: str
    role: str
    is_active: bool
    locale: str
    mfa_enabled: bool
    must_change_password: bool
    last_login_at: datetime | None = None
    created_at: datetime


class AcceptInviteRequest(BaseModel):
    token: str
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=12, max_length=256)
    locale: str = "zh-CN"


class AcceptInviteResponse(BaseModel):
    accepted: bool = True
    user_id: str
    email: EmailStr
    username: str
