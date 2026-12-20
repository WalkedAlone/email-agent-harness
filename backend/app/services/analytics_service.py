"""Evaluation and usage analytics for the user dashboard."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utc_now
from app.models.chat import ChatConversation, ChatMessage
from app.models.email import Attachment, EmailAccount, EmailMessage
from app.models.triage import TriageExample
from app.models.user import User
from app.services import usage_service


def analytics_overview(db: Session, user: User) -> dict[str, Any]:
    settings = get_settings()
    account_ids = list(
        db.scalars(select(EmailAccount.id).where(EmailAccount.user_id == user.id)).all()
    )

    triage_counts = {"urgent": 0, "normal": 0, "ignore": 0}
    total_triaged = 0
    if account_ids:
        rows = db.execute(
            select(EmailMessage.triage_category, func.count(EmailMessage.id))
            .where(
                EmailMessage.account_id.in_(account_ids),
                EmailMessage.deleted_at.is_(None),
                EmailMessage.triage_category.is_not(None),
            )
            .group_by(EmailMessage.triage_category)
        ).all()
        for category, count in rows:
            key = str(category or "").lower()
            if key in triage_counts:
                triage_counts[key] += int(count or 0)
            total_triaged += int(count or 0)

    examples = list(
        db.scalars(
            select(TriageExample).where(
                or_(
                    TriageExample.owner_user_id == user.id,
                    TriageExample.scope == "team",
                )
            )
        ).all()
    )
    reviewed_examples = [item for item in examples if item.model_category]
    correct = sum(1 for item in reviewed_examples if item.model_category == item.category)
    corrections = sum(1 for item in reviewed_examples if item.model_category != item.category)
    accuracy = round((correct / len(reviewed_examples)) * 100, 1) if reviewed_examples else None

    attachment_status_rows: dict[str, int] = {}
    total_attachments = 0
    if account_ids:
        rows = db.execute(
            select(Attachment.extraction_status, func.count(Attachment.id))
            .where(Attachment.account_id.in_(account_ids))
            .group_by(Attachment.extraction_status)
        ).all()
        for status, count in rows:
            attachment_status_rows[str(status or "unknown")] = int(count or 0)
            total_attachments += int(count or 0)
    ocr_denominator = (
        attachment_status_rows.get("extracted", 0)
        + attachment_status_rows.get("needs_ocr", 0)
        + attachment_status_rows.get("failed", 0)
    )
    ocr_success_rate = (
        round(attachment_status_rows.get("extracted", 0) / ocr_denominator * 100, 1)
        if ocr_denominator
        else None
    )

    conversation_count = int(
        db.scalar(
            select(func.count(ChatConversation.id)).where(ChatConversation.user_id == user.id)
        )
        or 0
    )
    chat_messages = list(
        db.scalars(
            select(ChatMessage).where(ChatMessage.user_id == user.id)
        ).all()
    )
    assistant_messages = [item for item in chat_messages if item.role == "assistant"]
    context_samples: list[int] = []
    truncated_contexts = 0
    chat_input_tokens = 0
    chat_output_tokens = 0
    for message in assistant_messages:
        usage = message.usage if isinstance(message.usage, dict) else {}
        chat_input_tokens += int(usage.get("input_tokens") or 0)
        chat_output_tokens += int(usage.get("output_tokens") or 0)
        context = usage.get("context_usage")
        if isinstance(context, dict) and context.get("estimated_input_tokens") is not None:
            context_samples.append(int(context.get("estimated_input_tokens") or 0))
            if context.get("history_truncated"):
                truncated_contexts += 1
    window_tokens = max(1024, int(settings.chat_context_window_tokens or 0))
    avg_context = round(sum(context_samples) / len(context_samples), 1) if context_samples else 0.0
    max_context = max(context_samples) if context_samples else 0
    avg_utilization = (
        round(avg_context / window_tokens * 100, 2) if context_samples and window_tokens else 0.0
    )

    usage = usage_service.usage_summary(db, user)
    return {
        "generated_at": utc_now(),
        "triage": {
            "total_triaged": total_triaged,
            "by_category": triage_counts,
            "reviewed": len(reviewed_examples),
            "corrections": corrections,
            "model_accuracy_pct": accuracy,
            "calibration_examples": len(examples),
        },
        "ocr": {
            "total_attachments": total_attachments,
            "by_status": attachment_status_rows,
            "success_rate_pct": ocr_success_rate,
        },
        "chat": {
            "conversations": conversation_count,
            "messages": len(chat_messages),
            "assistant_messages": len(assistant_messages),
            "context_window_tokens": window_tokens,
            "context_samples": len(context_samples),
            "avg_estimated_input_tokens": avg_context,
            "max_estimated_input_tokens": max_context,
            "avg_context_utilization_pct": avg_utilization,
            "truncated_contexts": truncated_contexts,
            "input_tokens": chat_input_tokens,
            "output_tokens": chat_output_tokens,
        },
        "usage": usage,
    }
