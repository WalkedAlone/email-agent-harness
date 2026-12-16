"""User data export for privacy/compliance requests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.text import clean_text
from app.models.email import EmailAccount, EmailMessage
from app.models.p2 import AutomationRule, EmailDraft, ExtractedEvent, ExtractedTask, Notification
from app.models.user import User
from app.services import usage_service
from app.services.audit_service import record_audit


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def export_user_data(db: Session, user: User) -> dict[str, Any]:
    accounts = list(
        db.scalars(
            select(EmailAccount)
            .where(EmailAccount.user_id == user.id)
            .order_by(EmailAccount.created_at.asc())
        ).all()
    )
    account_by_id = {account.id: account for account in accounts}
    messages = list(
        db.scalars(
            select(EmailMessage)
            .where(EmailMessage.account_id.in_([item.id for item in accounts]))
            .order_by(EmailMessage.sent_at.desc())
            .limit(1000)
        ).all()
    ) if accounts else []
    drafts = list(
        db.scalars(
            select(EmailDraft).where(EmailDraft.user_id == user.id).limit(500)
        ).all()
    )
    rules = list(
        db.scalars(
            select(AutomationRule).where(AutomationRule.user_id == user.id).limit(200)
        ).all()
    )
    tasks = list(
        db.scalars(
            select(ExtractedTask).where(ExtractedTask.user_id == user.id).limit(500)
        ).all()
    )
    events = list(
        db.scalars(
            select(ExtractedEvent).where(ExtractedEvent.user_id == user.id).limit(500)
        ).all()
    )
    notifications = list(
        db.scalars(
            select(Notification).where(Notification.user_id == user.id).limit(200)
        ).all()
    )
    record_audit(
        db,
        "privacy.data_exported",
        actor=user,
        resource_type="user",
        resource_id=user.id,
        details={"messages": len(messages), "drafts": len(drafts)},
    )
    db.commit()
    return {
        "exported_at": _iso(datetime.now().astimezone()),
        "profile": {
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "locale": user.locale,
            "mfa_enabled": user.mfa_enabled,
            "created_at": _iso(user.created_at),
        },
        "accounts": [
            {
                "id": account.id,
                "provider": account.provider,
                "email_address": account.email_address,
                "display_name": account.display_name,
                "account_type": account.account_type,
                "status": account.status,
                "created_at": _iso(account.created_at),
            }
            for account in accounts
        ],
        "messages": [
            {
                "id": message.id,
                "account_email": account_by_id.get(message.account_id).email_address
                if account_by_id.get(message.account_id)
                else None,
                "subject": clean_text(message.subject),
                "from_address": message.from_address,
                "to_addresses": list(message.to_addresses or []),
                "sent_at": _iso(message.sent_at),
                "body_text": clean_text(message.body_text),
                "deleted_at": _iso(message.deleted_at),
            }
            for message in messages
        ],
        "drafts": [
            {
                "id": draft.id,
                "folder": "draft",
                "mode": draft.mode,
                "subject": draft.subject,
                "to_addresses": list(draft.to_addresses or []),
                "body_text": draft.body_text,
                "status": draft.status,
                "created_at": _iso(draft.created_at),
            }
            for draft in drafts
        ],
        "rules": [
            {
                "id": rule.id,
                "name": rule.name,
                "status": rule.status,
                "conditions": rule.conditions or {},
                "actions": rule.actions or [],
            }
            for rule in rules
        ],
        "extracted_tasks": [
            {
                "id": task.id,
                "title": task.title,
                "description": task.description,
                "due_at": _iso(task.due_at),
                "status": task.status,
            }
            for task in tasks
        ],
        "extracted_events": [
            {
                "id": event.id,
                "title": event.title,
                "start_at": _iso(event.start_at),
                "end_at": _iso(event.end_at),
                "location": event.location,
                "status": event.status,
            }
            for event in events
        ],
        "notifications": [
            {"id": item.id, "title": item.title, "body": item.body, "created_at": _iso(item.created_at)}
            for item in notifications
        ],
        "usage": usage_service.usage_summary(db, user),
    }
