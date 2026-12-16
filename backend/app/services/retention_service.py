"""Tenant retention policy and scheduled-style cleanup executor."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.time import ensure_utc, utc_now
from app.models.audit import AuditLog
from app.models.email import Attachment, EmailMessage
from app.models.p3 import DataTombstone
from app.models.system import SystemSetting
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.deletion_service import find_blocking_hold, permanent_delete_message

POLICY_KEY = "retention_policy"


def default_retention_policy() -> dict[str, int]:
    settings = get_settings()
    return {
        "trash_days": settings.trash_retention_days,
        "attachment_temp_days": settings.attachment_temp_retention_days,
        "email_cache_days": settings.email_cache_retention_days,
        "email_metadata_days": settings.email_metadata_retention_days,
        "audit_log_days": settings.audit_log_retention_days,
        "backup_days": settings.backup_retention_days,
    }


def get_retention_policy(db: Session) -> dict[str, int]:
    policy = default_retention_policy()
    row = db.get(SystemSetting, POLICY_KEY)
    if row and row.value:
        try:
            stored = json.loads(row.value)
            if isinstance(stored, dict):
                for key in policy:
                    if key in stored:
                        try:
                            policy[key] = max(0, int(stored[key]))
                        except (TypeError, ValueError):
                            pass
        except json.JSONDecodeError:
            pass
    return policy


def update_retention_policy(db: Session, admin: User, updates: dict[str, Any]) -> dict[str, int]:
    policy = get_retention_policy(db)
    for key, value in updates.items():
        if key not in policy or value is None:
            continue
        try:
            days = int(value)
        except (TypeError, ValueError) as exc:
            raise AppError("invalid_retention_value", f"{key} must be an integer.", status_code=400) from exc
        if days < 0 or days > 3650:
            raise AppError(
                "invalid_retention_value",
                f"{key} must be between 0 and 3650 days.",
                status_code=400,
            )
        policy[key] = days
    row = db.get(SystemSetting, POLICY_KEY)
    if row is None:
        row = SystemSetting(key=POLICY_KEY, value="{}")
        db.add(row)
    row.value = json.dumps(policy)
    record_audit(
        db,
        "admin.retention_policy_updated",
        actor=admin,
        resource_type="retention_policy",
        resource_id=POLICY_KEY,
        details=policy,
    )
    db.commit()
    return policy


def run_retention_cleanup(
    db: Session,
    *,
    now: datetime | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    current = ensure_utc(now) if now else utc_now()
    policy = get_retention_policy(db)
    summary: dict[str, Any] = {
        "dry_run": dry_run,
        "ran_at": current.isoformat(),
        "policy": policy,
        "trash_deleted": 0,
        "trash_blocked": 0,
        "metadata_deleted": 0,
        "metadata_blocked": 0,
        "attachment_content_expired": 0,
        "message_cache_cleared": 0,
        "audit_logs_deleted": 0,
    }

    trash_cutoff = current - timedelta(days=policy["trash_days"])
    trash_messages = list(
        db.scalars(
            select(EmailMessage).where(
                EmailMessage.deleted_at.is_not(None),
                EmailMessage.deleted_at <= trash_cutoff,
            )
        ).all()
    )
    for message in trash_messages:
        hold = find_blocking_hold(db, message)
        if hold is not None:
            summary["trash_blocked"] += 1
            continue
        if dry_run:
            summary["trash_deleted"] += 1
            continue
        try:
            permanent_delete_message(db, message, user=_system_user(db), reason="trash_retention_expired")
            summary["trash_deleted"] += 1
        except AppError:
            summary["trash_blocked"] += 1

    metadata_cutoff = current - timedelta(days=policy["email_metadata_days"])
    if metadata_cutoff < current:
        old_messages = list(
            db.scalars(
                select(EmailMessage)
                .where(EmailMessage.sent_at.is_not(None), EmailMessage.sent_at <= metadata_cutoff)
                .order_by(EmailMessage.sent_at.asc())
                .limit(500)
            ).all()
        )
        for message in old_messages:
            if message.deleted_at is not None:
                continue
            hold = find_blocking_hold(db, message)
            if hold is not None:
                summary["metadata_blocked"] += 1
                continue
            if dry_run:
                summary["metadata_deleted"] += 1
                continue
            try:
                permanent_delete_message(db, message, user=_system_user(db), reason="email_metadata_expired")
                summary["metadata_deleted"] += 1
            except AppError:
                summary["metadata_blocked"] += 1

    attachment_cutoff = current - timedelta(days=policy["attachment_temp_days"])
    attachments = list(
        db.scalars(
            select(Attachment).where(
                Attachment.created_at <= attachment_cutoff,
                (Attachment.content.is_not(None) | Attachment.extracted_text.is_not(None)),
            )
        ).all()
    )
    for attachment in attachments:
        message = db.get(EmailMessage, attachment.message_id)
        if message is not None and find_blocking_hold(db, message) is not None:
            continue
        summary["attachment_content_expired"] += 1
        if not dry_run:
            attachment.content = None
            attachment.extracted_text = None
            attachment.extraction_status = "expired"
            attachment.extracted_at = current

    cache_cutoff = current - timedelta(days=policy["email_cache_days"])
    cached_messages = list(
        db.scalars(
            select(EmailMessage)
            .where(
                EmailMessage.sent_at.is_not(None),
                EmailMessage.sent_at <= cache_cutoff,
                (EmailMessage.body_text != "") | (EmailMessage.body_html != "") | (EmailMessage.snippet != ""),
            )
            .limit(1000)
        ).all()
    )
    for message in cached_messages:
        if find_blocking_hold(db, message) is not None:
            continue
        summary["message_cache_cleared"] += 1
        if not dry_run:
            message.body_text = ""
            message.body_html = ""
            message.snippet = ""

    audit_cutoff = current - timedelta(days=policy["audit_log_days"])
    if policy["audit_log_days"] >= 0:
        audit_count = db.query(AuditLog).filter(AuditLog.created_at <= audit_cutoff).count()
        summary["audit_logs_deleted"] = audit_count
        if not dry_run and audit_count:
            db.execute(delete(AuditLog).where(AuditLog.created_at <= audit_cutoff))

    if not dry_run:
        record_audit(
            db,
            "retention.cleanup_run",
            resource_type="retention_policy",
            resource_id=POLICY_KEY,
            details=summary,
        )
        db.commit()
    return summary


def _system_user(db: Session) -> User | None:
    """Return an admin actor for system-initiated deletions, if one exists."""
    return db.scalar(select(User).where(User.role == "admin").order_by(User.created_at.asc()))


def list_tombstones(db: Session, *, limit: int = 200) -> list[DataTombstone]:
    return list(
        db.scalars(
            select(DataTombstone).order_by(DataTombstone.deleted_at.desc()).limit(limit)
        ).all()
    )
