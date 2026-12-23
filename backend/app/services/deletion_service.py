"""Recycle bin, permanent deletion jobs, legal-hold checks and tombstones."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.time import utc_now
from app.models.email import Attachment, EmailAccount, EmailMessage, EmailThread
from app.models.p2 import ExtractedEvent, ExtractedTask, Notification
from app.models.p3 import DataTombstone, DeletionJob, LegalHold
from app.models.user import User
from app.services import vector_index_service
from app.services.audit_service import record_audit

PROTECTING_HOLD_STATUSES = {"pending_approval", "active", "release_pending"}


def serialize_job(job: DeletionJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "requested_by_user_id": job.requested_by_user_id,
        "target_type": job.target_type,
        "target_id": job.target_id,
        "mode": job.mode,
        "status": job.status,
        "reason": job.reason,
        "details": job.details or {},
        "attempts": job.attempts,
        "error": job.error,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "updated_at": job.updated_at,
    }


def serialize_hold(hold: LegalHold) -> dict[str, Any]:
    return {
        "id": hold.id,
        "target_type": hold.target_type,
        "target_id": hold.target_id,
        "scope": hold.scope or {},
        "reason": hold.reason,
        "basis": hold.basis,
        "status": hold.status,
        "requested_by_user_id": hold.requested_by_user_id,
        "approved_by_user_id": hold.approved_by_user_id,
        "approved_at": hold.approved_at,
        "release_requested_by_user_id": hold.release_requested_by_user_id,
        "release_approved_by_user_id": hold.release_approved_by_user_id,
        "release_approved_at": hold.release_approved_at,
        "release_reason": hold.release_reason,
        "created_at": hold.created_at,
        "updated_at": hold.updated_at,
    }


def serialize_trash_message(message: EmailMessage, account_email: str | None) -> dict[str, Any]:
    return {
        "id": message.id,
        "account_id": message.account_id,
        "account_email": account_email,
        "thread_id": message.thread_id,
        "subject": message.subject,
        "from_address": message.from_address,
        "sent_at": message.sent_at,
        "snippet": message.snippet,
        "deleted_at": message.deleted_at,
        "deleted_by": message.deleted_by,
    }


def get_owned_message(
    db: Session, user: User, message_id: str
) -> tuple[EmailMessage, EmailAccount]:
    message = db.get(EmailMessage, message_id)
    if message is None:
        raise NotFoundError("Message not found.", code="message_not_found")
    account = db.get(EmailAccount, message.account_id)
    if account is None or account.user_id != user.id:
        raise NotFoundError("Message not found.", code="message_not_found")
    return message, account


def find_blocking_hold(db: Session, message: EmailMessage) -> LegalHold | None:
    account = db.get(EmailAccount, message.account_id)
    keys: list[tuple[str, str]] = [("email_message", message.id)]
    keys.append(("email_account", message.account_id))
    if account is not None:
        keys.append(("user", account.user_id))
    for target_type, target_id in keys:
        hold = db.scalar(
            select(LegalHold).where(
                LegalHold.target_type == target_type,
                LegalHold.target_id == target_id,
                LegalHold.status.in_(PROTECTING_HOLD_STATUSES),
            )
        )
        if hold is not None:
            return hold
    return None


def list_trash(db: Session, user: User, *, limit: int = 100) -> list[dict[str, Any]]:
    rows = db.execute(
        select(EmailMessage, EmailAccount.email_address)
        .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
        .where(
            EmailAccount.user_id == user.id,
            EmailMessage.deleted_at.is_not(None),
        )
        .order_by(EmailMessage.deleted_at.desc())
        .limit(limit)
    ).all()
    return [serialize_trash_message(message, email) for message, email in rows]


def soft_delete_message(db: Session, user: User, message_id: str, reason: str = "") -> EmailMessage:
    message, _account = get_owned_message(db, user, message_id)
    if message.deleted_at is None:
        message.deleted_at = utc_now()
        message.deleted_by = user.id
        vector_index_service.delete_message_embedding(db, message.id)
        record_audit(
            db,
            "email.message_trashed",
            actor=user,
            resource_type="email_message",
            resource_id=message.id,
            details={"reason": reason},
        )
        db.commit()
    return message


def restore_message(db: Session, user: User, message_id: str) -> EmailMessage:
    message, _account = get_owned_message(db, user, message_id)
    if message.deleted_at is None:
        raise AppError("message_not_trashed", "Message is not in trash.", status_code=400)
    message.deleted_at = None
    message.deleted_by = None
    vector_index_service.index_message(db, message)
    record_audit(
        db,
        "email.message_restored",
        actor=user,
        resource_type="email_message",
        resource_id=message.id,
    )
    db.commit()
    return message


def _purge_message_core(db: Session, message: EmailMessage, reason: str) -> dict[str, Any]:
    message_id = message.id
    thread_id = message.thread_id
    account_id = message.account_id
    vector_index_service.delete_message_embedding(db, message_id)
    attachments = db.query(Attachment).filter(Attachment.message_id == message_id).delete()
    tasks = db.query(ExtractedTask).filter(ExtractedTask.message_id == message_id).delete()
    events = db.query(ExtractedEvent).filter(ExtractedEvent.message_id == message_id).delete()
    db.query(Notification).filter(
        Notification.resource_type == "email_message",
        Notification.resource_id == message_id,
    ).delete()
    db.delete(message)
    db.flush()
    if thread_id:
        remaining = db.scalar(
            select(func.count(EmailMessage.id)).where(EmailMessage.thread_id == thread_id)
        )
        thread = db.get(EmailThread, thread_id)
        if thread is not None:
            if int(remaining or 0) == 0:
                db.delete(thread)
            else:
                thread.message_count = int(remaining or 0)
                last_sent = db.scalar(
                    select(func.max(EmailMessage.sent_at)).where(
                        EmailMessage.thread_id == thread_id
                    )
                )
                if last_sent is not None:
                    thread.last_message_at = last_sent
    tombstone = db.scalar(
        select(DataTombstone).where(
            DataTombstone.target_type == "email_message",
            DataTombstone.target_id == message_id,
        )
    )
    if tombstone is None:
        db.add(
            DataTombstone(
                target_type="email_message",
                target_id=message_id,
                reason=reason,
            )
        )
    else:
        tombstone.deleted_at = utc_now()
        tombstone.reason = reason
    return {
        "message_id": message_id,
        "account_id": account_id,
        "attachments_deleted": attachments,
        "tasks_deleted": tasks,
        "events_deleted": events,
    }


def permanent_delete_message(
    db: Session,
    message: EmailMessage,
    *,
    user: User | None,
    reason: str = "user_permanent_delete",
) -> DeletionJob:
    job = DeletionJob(
        requested_by_user_id=user.id if user else None,
        target_type="email_message",
        target_id=message.id,
        mode="permanent",
        reason=reason,
        status="queued",
        attempts=0,
        started_at=utc_now(),
        details={"account_id": message.account_id, "subject": message.subject},
    )
    db.add(job)
    db.flush()
    hold = find_blocking_hold(db, message)
    if hold is not None:
        job.status = "blocked"
        job.error = f"Blocked by legal hold {hold.id}."
        job.details = {**(job.details or {}), "legal_hold_id": hold.id}
        job.completed_at = utc_now()
        record_audit(
            db,
            "email.message_delete_blocked",
            actor=user,
            resource_type="email_message",
            resource_id=message.id,
            details={"job_id": job.id, "legal_hold_id": hold.id},
        )
        db.commit()
        raise AppError(
            "legal_hold_active",
            "This message is protected by an active legal hold and cannot be deleted.",
            status_code=409,
            details={"hold_id": hold.id, "job_id": job.id},
        )
    details = _purge_message_core(db, message, reason)
    job.status = "completed"
    job.details = {**(job.details or {}), **details}
    job.completed_at = utc_now()
    job.attempts = 1
    record_audit(
        db,
        "email.message_permanently_deleted",
        actor=user,
        resource_type="email_message",
        resource_id=job.target_id,
        details={"job_id": job.id, **details},
    )
    db.commit()
    return job


def delete_message_permanently(db: Session, user: User, message_id: str, reason: str = "") -> DeletionJob:
    message, _account = get_owned_message(db, user, message_id)
    return permanent_delete_message(db, message, user=user, reason=reason or "user_permanent_delete")


def empty_trash(db: Session, user: User) -> dict[str, Any]:
    messages = list(
        db.scalars(
            select(EmailMessage)
            .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
            .where(EmailAccount.user_id == user.id, EmailMessage.deleted_at.is_not(None))
        ).all()
    )
    deleted = 0
    blocked = 0
    jobs: list[str] = []
    for message in messages:
        try:
            job = permanent_delete_message(db, message, user=user, reason="trash_empty")
            jobs.append(job.id)
            deleted += 1
        except AppError as exc:
            if exc.code == "legal_hold_active":
                blocked += 1
            else:
                raise
    return {"processed": len(messages), "deleted": deleted, "blocked": blocked, "job_ids": jobs}


def admin_batch_delete(
    db: Session,
    admin: User,
    message_ids: list[str],
    *,
    confirm: bool,
    reason: str = "",
) -> dict[str, Any]:
    if not confirm:
        raise AppError(
            "confirmation_required",
            "Batch deletion requires confirm=true.",
            status_code=400,
        )
    if not message_ids:
        raise AppError("message_ids_required", "At least one message id is required.", status_code=400)
    deleted: list[str] = []
    blocked: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    for message_id in message_ids:
        message = db.get(EmailMessage, message_id)
        if message is None:
            failed.append({"message_id": message_id, "error": "not_found"})
            continue
        try:
            permanent_delete_message(
                db, message, user=admin, reason=reason or "admin_batch_delete"
            )
            deleted.append(message_id)
        except AppError as exc:
            if exc.code == "legal_hold_active":
                blocked.append(
                    {
                        "message_id": message_id,
                        "hold_id": str(exc.details.get("hold_id", "")),
                    }
                )
            else:
                failed.append({"message_id": message_id, "error": exc.code})
    record_audit(
        db,
        "admin.batch_delete_executed",
        actor=admin,
        resource_type="email_message",
        details={"deleted": len(deleted), "blocked": len(blocked), "failed": len(failed)},
    )
    db.commit()
    return {
        "requested": len(message_ids),
        "deleted": deleted,
        "blocked": blocked,
        "failed": failed,
    }


def list_deletion_jobs(db: Session, *, limit: int = 100) -> list[DeletionJob]:
    return list(
        db.scalars(
            select(DeletionJob).order_by(DeletionJob.created_at.desc()).limit(limit)
        ).all()
    )


def apply_tombstones(db: Session) -> dict[str, int]:
    """Remove restored rows that have a permanent-deletion tombstone."""
    tombstones = list(
        db.scalars(
            select(DataTombstone).where(DataTombstone.target_type == "email_message")
        ).all()
    )
    removed = 0
    for tombstone in tombstones:
        message = db.get(EmailMessage, tombstone.target_id)
        if message is None:
            continue
        _purge_message_core(db, message, "tombstone_replay")
        removed += 1
    db.commit()
    return {"tombstones": len(tombstones), "removed": removed}
