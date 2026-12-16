"""P3 governance request schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class RetentionPolicyUpdateRequest(BaseModel):
    trash_days: int | None = Field(default=None, ge=0, le=3650)
    attachment_temp_days: int | None = Field(default=None, ge=0, le=3650)
    email_cache_days: int | None = Field(default=None, ge=0, le=3650)
    email_metadata_days: int | None = Field(default=None, ge=0, le=3650)
    audit_log_days: int | None = Field(default=None, ge=0, le=3650)
    backup_days: int | None = Field(default=None, ge=0, le=3650)


class RetentionRunRequest(BaseModel):
    dry_run: bool = True


class SecurityPolicyUpdateRequest(BaseModel):
    require_mfa_for_employees: bool | None = None
    session_idle_minutes: int | None = Field(default=None, ge=5, le=480)
    admin_session_idle_minutes: int | None = Field(default=None, ge=5, le=240)
    max_session_hours: int | None = Field(default=None, ge=1, le=24)
    password_min_length: int | None = Field(default=None, ge=12, le=128)


class LegalHoldCreateRequest(BaseModel):
    target_type: Literal["email_message", "email_account", "user"]
    target_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=4000)
    basis: str = Field(min_length=1, max_length=4000)
    scope: dict[str, Any] = {}


class HoldDecisionRequest(BaseModel):
    approve: bool = True
    note: str = Field(default="", max_length=2000)


class HoldReleaseRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=4000)


class BatchDeleteRequest(BaseModel):
    message_ids: list[str] = Field(min_length=1)
    confirm: bool = False
    reason: str = Field(default="", max_length=2000)


class TrashMessageResponse(BaseModel):
    id: str
    account_id: str
    account_email: str | None = None
    thread_id: str | None = None
    subject: str
    from_address: str
    sent_at: datetime | None = None
    snippet: str
    deleted_at: datetime | None = None
    deleted_by: str | None = None
