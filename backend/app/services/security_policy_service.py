"""Enterprise security policy: session timeouts and MFA requirements."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.system import SystemSetting
from app.models.user import User
from app.services.audit_service import record_audit

POLICY_KEY = "security_policy"


def default_security_policy() -> dict[str, Any]:
    settings = get_settings()
    return {
        "require_mfa_for_employees": settings.require_mfa_for_employees,
        "session_idle_minutes": settings.refresh_idle_minutes,
        "admin_session_idle_minutes": settings.admin_refresh_idle_minutes,
        "max_session_hours": settings.max_session_hours,
        "password_min_length": settings.password_min_length,
    }


def get_security_policy(db: Session) -> dict[str, Any]:
    policy = default_security_policy()
    row = db.get(SystemSetting, POLICY_KEY)
    if row and row.value:
        try:
            stored = json.loads(row.value)
            if isinstance(stored, dict):
                policy.update(stored)
        except json.JSONDecodeError:
            pass
    return policy


def update_security_policy(db: Session, admin: User, updates: dict[str, Any]) -> dict[str, Any]:
    policy = get_security_policy(db)
    for key, value in updates.items():
        if value is None or key not in policy:
            continue
        if key in {"require_mfa_for_employees"}:
            policy[key] = bool(value)
        else:
            try:
                number = int(value)
            except (TypeError, ValueError) as exc:
                raise AppError("invalid_security_policy", f"{key} must be an integer.", status_code=400) from exc
            minimums = {
                "session_idle_minutes": 5,
                "admin_session_idle_minutes": 5,
                "max_session_hours": 1,
                "password_min_length": 12,
            }
            maximums = {
                "session_idle_minutes": 480,
                "admin_session_idle_minutes": 240,
                "max_session_hours": 24,
                "password_min_length": 128,
            }
            if number < minimums[key] or number > maximums[key]:
                raise AppError(
                    "invalid_security_policy",
                    f"{key} must be between {minimums[key]} and {maximums[key]}.",
                    status_code=400,
                )
            policy[key] = number
    row = db.get(SystemSetting, POLICY_KEY)
    if row is None:
        row = SystemSetting(key=POLICY_KEY, value="{}")
        db.add(row)
    row.value = json.dumps(policy)
    record_audit(
        db,
        "admin.security_policy_updated",
        actor=admin,
        resource_type="security_policy",
        resource_id=POLICY_KEY,
        details=policy,
    )
    db.commit()
    return policy
