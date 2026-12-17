"""Mailbox synchronization service: folders, cursors, dedupe, threads, attachments."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.email.base import (
    AccountContext,
    AuthExpiredError,
    ConnectorError,
    FolderInfo,
    RawMessage,
)
from app.connectors.email.factory import account_context, build_connector, encrypt_credentials
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.time import ensure_utc, utc_now
from app.models.email import (
    Attachment,
    EmailAccount,
    EmailMessage,
    EmailThread,
    MailboxFolder,
    SyncCursor,
)
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.email_account_service import get_owned_account

_SUBJECT_PREFIX = re.compile(r"^\s*(re|fwd?|回复|转发)\s*[:：]\s*", re.IGNORECASE)


def normalize_subject(subject: str) -> str:
    value = " ".join((subject or "").split())
    while True:
        updated = _SUBJECT_PREFIX.sub("", value, count=1).strip()
        if updated == value:
            break
        value = updated
    return value.lower()


def _snippet(raw: RawMessage) -> str:
    if raw.snippet:
        return raw.snippet[:240]
    return " ".join((raw.body_text or "").split())[:240]


def ensure_folders(
    db: Session,
    account: EmailAccount,
    connector: Any,
    context: AccountContext,
) -> list[MailboxFolder]:
    folder_infos = connector.list_folders(context)
    existing = {
        folder.provider_folder_id: folder
        for folder in db.scalars(
            select(MailboxFolder).where(MailboxFolder.account_id == account.id)
        ).all()
    }
    folders: list[MailboxFolder] = []
    for info in folder_infos:
        folder = existing.get(info.provider_folder_id)
        if folder is None:
            folder = MailboxFolder(
                account_id=account.id,
                provider_folder_id=info.provider_folder_id,
                name=info.name,
                role=info.role,
                unread_count=info.unread_count,
                is_selectable=info.is_selectable,
            )
            db.add(folder)
            db.flush()
        else:
            folder.name = info.name
            folder.role = info.role
            folder.unread_count = info.unread_count
            folder.is_selectable = info.is_selectable
        folders.append(folder)
    return folders


def _upsert_message(
    db: Session,
    account: EmailAccount,
    folder: MailboxFolder,
    raw: RawMessage,
) -> tuple[bool, bool, int, EmailMessage]:
    """Return (message_created, thread_created, attachments_created, message)."""
    thread_created = 0
    provider_thread_id = raw.provider_thread_id or raw.rfc_message_id or normalize_subject(raw.subject)
    thread = db.scalar(
        select(EmailThread).where(
            EmailThread.account_id == account.id,
            EmailThread.provider_thread_id == provider_thread_id,
        )
    )
    if thread is None:
        thread = EmailThread(
            account_id=account.id,
            provider_thread_id=provider_thread_id,
            subject_norm=normalize_subject(raw.subject),
            message_count=0,
            last_message_at=ensure_utc(raw.sent_at) if raw.sent_at else utc_now(),
        )
        db.add(thread)
        db.flush()
        thread_created = 1

    existing = db.scalar(
        select(EmailMessage).where(
            EmailMessage.account_id == account.id,
            EmailMessage.provider_message_id == raw.provider_message_id,
        )
    )
    sent_at = ensure_utc(raw.sent_at) if raw.sent_at else utc_now()
    created = False
    attachments_created = 0
    if existing is None:
        message = EmailMessage(
            account_id=account.id,
            thread_id=thread.id,
            folder_id=folder.id,
            provider_message_id=raw.provider_message_id,
            rfc_message_id=raw.rfc_message_id,
            in_reply_to=raw.in_reply_to,
            references=list(raw.references or []),
            from_address=raw.from_address,
            from_name=raw.from_name,
            to_addresses=list(raw.to_addresses or []),
            cc_addresses=list(raw.cc_addresses or []),
            bcc_addresses=list(raw.bcc_addresses or []),
            subject=raw.subject,
            body_text=raw.body_text or "",
            body_html=raw.body_html or "",
            snippet=_snippet(raw),
            sent_at=sent_at,
            received_at=ensure_utc(raw.received_at) if raw.received_at else sent_at,
            labels=list(raw.labels or []),
            flags=list(raw.flags or []),
            is_read=raw.is_read,
            is_important=raw.is_important,
            has_attachments=bool(raw.attachments),
            raw_object_key=raw.raw_object_key,
        )
        db.add(message)
        db.flush()
        created = True
        thread.message_count = int(thread.message_count or 0) + 1
        settings = get_settings()
        for attachment in (raw.attachments or [])[: settings.max_attachments_per_message]:
            content = attachment.content
            if content is not None and len(content) > settings.max_attachment_bytes:
                content = None
            digest = (
                hashlib.sha256(content).hexdigest()
                if content is not None
                else attachment.sha256
            )
            db.add(
                Attachment(
                    message_id=message.id,
                    account_id=account.id,
                    provider_attachment_id=attachment.provider_attachment_id,
                    filename=attachment.filename,
                    mime_type=attachment.mime_type,
                    size_bytes=len(content) if content is not None else attachment.size_bytes,
                    object_key=attachment.object_key,
                    sha256=digest,
                    content=content,
                    scan_status="clean" if content is not None else "metadata_only",
                    extraction_status="pending" if content is not None else "no_content",
                )
            )
            attachments_created += 1
    else:
        message = existing
        existing.thread_id = thread.id
        existing.folder_id = folder.id
        existing.rfc_message_id = raw.rfc_message_id or existing.rfc_message_id
        existing.in_reply_to = raw.in_reply_to or existing.in_reply_to
        existing.references = list(raw.references or [])
        existing.from_address = raw.from_address
        existing.from_name = raw.from_name
        existing.to_addresses = list(raw.to_addresses or [])
        existing.cc_addresses = list(raw.cc_addresses or [])
        existing.bcc_addresses = list(raw.bcc_addresses or [])
        existing.subject = raw.subject
        existing.body_text = raw.body_text or existing.body_text
        existing.body_html = raw.body_html or existing.body_html
        existing.snippet = _snippet(raw)
        existing.sent_at = sent_at
        existing.received_at = ensure_utc(raw.received_at) if raw.received_at else sent_at
        existing.labels = list(raw.labels or [])
        existing.flags = list(raw.flags or [])
        existing.is_read = raw.is_read
        existing.is_important = raw.is_important
        existing.has_attachments = bool(raw.attachments) or existing.has_attachments
        existing.raw_object_key = raw.raw_object_key or existing.raw_object_key

    if thread.subject_norm == "":
        thread.subject_norm = normalize_subject(raw.subject)
    last_message_at = ensure_utc(thread.last_message_at) if thread.last_message_at else None
    if last_message_at is None or sent_at > last_message_at:
        thread.last_message_at = sent_at
    return created, bool(thread_created), attachments_created, message


def sync_account(
    db: Session,
    user: User,
    account_id: str,
    *,
    since_days: int | None = None,
    limit: int | None = None,
    ip_address: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    account = get_owned_account(db, user, account_id)
    if not account.sync_enabled:
        raise AppError("sync_disabled", "Sync is disabled for this mailbox.", status_code=400)
    connector = build_connector(account)
    context = account_context(account)
    original_credentials = dict(context.credentials)
    effective_limit = limit or settings.sync_page_limit
    effective_since_days = since_days or settings.initial_sync_days

    counts = {
        "messages_created": 0,
        "messages_updated": 0,
        "threads_created": 0,
        "attachments_created": 0,
        "folders_synced": 0,
    }
    current_cursor: SyncCursor | None = None
    try:
        folders = ensure_folders(db, account, connector, context)
        target_folders = [folder for folder in folders if folder.role in {"inbox", "sent"}]
        for folder in target_folders:
            cursor_row = db.scalar(
                select(SyncCursor).where(
                    SyncCursor.account_id == account.id,
                    SyncCursor.folder_id == folder.id,
                )
            )
            if cursor_row is None:
                cursor_row = SyncCursor(
                    account_id=account.id,
                    folder_id=folder.id,
                    cursor_type="page",
                    status="idle",
                )
                db.add(cursor_row)
                db.flush()
            current_cursor = cursor_row
            cursor = cursor_row.cursor_value
            uid_validity = cursor_row.uid_validity
            pages = 0
            while pages < 100:
                page = connector.sync(
                    context,
                    FolderInfo(
                        provider_folder_id=folder.provider_folder_id,
                        name=folder.name,
                        role=folder.role,
                    ),
                    cursor,
                    limit=effective_limit,
                    since_days=effective_since_days,
                    uid_validity=uid_validity,
                )
                for raw in page.messages:
                    created, thread_created, attachments_created, message = _upsert_message(
                        db, account, folder, raw
                    )
                    if created:
                        counts["messages_created"] += 1
                        from app.services.rule_service import evaluate_rules_for_message

                        evaluate_rules_for_message(db, user, message)
                    else:
                        counts["messages_updated"] += 1
                    if thread_created:
                        counts["threads_created"] += 1
                    counts["attachments_created"] += attachments_created
                cursor = page.next_cursor
                if page.uid_validity:
                    uid_validity = page.uid_validity
                    cursor_row.uid_validity = page.uid_validity
                cursor_row.cursor_value = cursor
                cursor_row.last_sync_at = utc_now()
                cursor_row.status = "idle"
                cursor_row.error = None
                if not page.has_more:
                    break
                pages += 1
            counts["folders_synced"] += 1
            folder.unread_count = int(
                db.scalar(
                    select(func.count())
                    .select_from(EmailMessage)
                    .where(EmailMessage.folder_id == folder.id, EmailMessage.is_read.is_(False))
                )
                or 0
            )
        now = utc_now()
        if context.credentials != original_credentials:
            account.credentials_encrypted = encrypt_credentials(context.credentials)
        account.last_sync_at = now
        account.status = "connected"
        account.sync_error = None
        record_audit(
            db,
            "email.account_synced",
            actor=user,
            resource_type="email_account",
            resource_id=account.id,
            details=counts,
            ip_address=ip_address,
        )
        db.commit()
        return {
            "account_id": account.id,
            **counts,
            "status": account.status,
            "last_sync_at": account.last_sync_at,
        }
    except ConnectorError as exc:
        if context.credentials != original_credentials:
            account.credentials_encrypted = encrypt_credentials(context.credentials)
        if current_cursor is not None:
            current_cursor.status = "error"
            current_cursor.error = str(exc)[:1000]
        account.status = "needs_reauth" if isinstance(exc, AuthExpiredError) else "error"
        account.sync_error = str(exc)[:1000]
        record_audit(
            db,
            "email.account_sync_failed",
            actor=user,
            resource_type="email_account",
            resource_id=account.id,
            details={"code": exc.code, "error": str(exc)[:500]},
            ip_address=ip_address,
        )
        db.commit()
        raise AppError(
            "mailbox_sync_failed",
            f"Mailbox sync failed: {exc}",
            status_code=502 if not isinstance(exc, AuthExpiredError) else 400,
            details={"connector_error": exc.code},
        ) from exc
