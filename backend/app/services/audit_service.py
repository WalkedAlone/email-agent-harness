"""Audit logging service."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.models.audit import AuditLog
from app.models.user import User


def record_audit(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    resource_type: str = "",
    resource_id: str = "",
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or None,
        ip_address=ip_address,
        request_id=request_id or request_id_var.get(),
    )
    db.add(entry)
    return entry
