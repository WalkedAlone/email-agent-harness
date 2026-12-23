"""Mailbox synchronization service: folders, cursors, dedupe, threads, attachments."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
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
from app.core.text import clean_text
from app.core.time import ensure_utc, utc_now
from app.models.email import (
    Attachment,
    EmailAccount,
    EmailMessage,
    EmailThread,
    MailboxFolder,
    SyncCursor,
)
from app.models.p2 import OutboxItem
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.email_account_service import get_owned_account

_SUBJECT_PREFIX = re.compile(r"^\s*(re|fwd?|回复|转发)\s*[:：]\s*", re.IGNORECASE)
logger = logging.getLogger(__name__)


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
    if existing is None and raw.rfc_message_id:
        # Locally saved sent messages use the SMTP Message-ID so a later SENT
        # folder sync can match them even when the provider uses UID instead.
        existing = db.scalar(
            select(EmailMessage)
            .where(
                EmailMessage.account_id == account.id,
                EmailMessage.rfc_message_id == raw.rfc_message_id,
            )
            .limit(1)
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
        if existing.thread_id and existing.thread_id != thread.id:
            # A locally stored sent message can be matched during SENT-folder
            # sync and moved into the provider's real thread. Keep the Outbox
            # link pointing at the thread that actually contains the message.
            old_thread = db.get(EmailThread, existing.thread_id)
            if old_thread is not None:
                old_thread.message_count = max(0, int(old_thread.message_count or 0) - 1)
            thread.message_count = int(thread.message_count or 0) + 1
            for outbox_row in db.scalars(
                select(OutboxItem).where(OutboxItem.message_id == existing.id)
            ).all():
                outbox_row.thread_id = thread.id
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
        # Preserve local read state: opening a thread marks it read even when
        # the upstream provider still reports UNREAD on the next sync.
        existing.is_read = bool(existing.is_read or raw.is_read)
        existing.is_important = raw.is_important
        existing.has_attachments = bool(raw.attachments) or existing.has_attachments
        existing.raw_object_key = raw.raw_object_key or existing.raw_object_key

    if thread.subject_norm == "":
        thread.subject_norm = normalize_subject(raw.subject)
    last_message_at = ensure_utc(thread.last_message_at) if thread.last_message_at else None
    if last_message_at is None or sent_at > last_message_at:
        thread.last_message_at = sent_at
    return created, bool(thread_created), attachments_created, message


def _auto_extract_attachments(
    db: Session, user: User, account_id: str, created_inbox: list[tuple[str, float]]
) -> int:
    settings = get_settings()
    if not settings.auto_extract_attachments:
        return 0
    limit = max(0, settings.auto_extract_max_attachments_per_sync)
    if limit == 0:
        return 0

    from app.services import attachment_service

    ocr_ready = bool(settings.ocr_enabled and settings.ocr_service_url)
    stmt = (
        select(Attachment)
        .join(EmailMessage, Attachment.message_id == EmailMessage.id)
        .join(EmailAccount, Attachment.account_id == EmailAccount.id)
        .where(
            Attachment.account_id == account_id,
            EmailAccount.user_id == user.id,
            EmailMessage.deleted_at.is_(None),
            Attachment.content.is_not(None),
            Attachment.extraction_status.in_(["pending", "needs_ocr"]),
        )
    )
    if ocr_ready:
        # Retry previously "needs_ocr" attachments (e.g. synced before OCR was enabled),
        # but apply a short cooldown so a blank/unreadable PDF is not re-OCR'd every cycle.
        retry_before = utc_now() - timedelta(minutes=10)
        stmt = stmt.where(
            or_(
                Attachment.extraction_status == "pending",
                and_(
                    Attachment.extraction_status == "needs_ocr",
                    or_(
                        Attachment.extracted_at.is_(None),
                        Attachment.extracted_at <= retry_before,
                    ),
                ),
            )
        )
    else:
        stmt = stmt.where(Attachment.extraction_status == "pending")
    attachments = list(
        db.scalars(
            stmt.order_by(Attachment.created_at.desc()).limit(limit)
        ).all()
    )
    if not attachments and not created_inbox:
        return 0
    extracted = 0
    for attachment in attachments:
        attachment_id = attachment.id
        try:
            updated = attachment_service.extract_attachment(db, user, attachment_id)
            if updated.extraction_status == "extracted":
                extracted += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(
                "auto_attachment_extract_failed",
                extra={"attachment_id": attachment_id, "error": str(exc)[:300]},
            )
    return extracted


def _create_new_mail_notifications(
    db: Session, user: User, created_inbox: list[tuple[str, float]]
) -> int:
    settings = get_settings()
    if not settings.new_mail_notifications_enabled or not created_inbox:
        return 0

    from app.models.p2 import Notification

    created = 0
    for message_id, _sent_ts in created_inbox:
        message = db.get(EmailMessage, message_id)
        if message is None:
            continue
        category = (message.triage_category or "").lower()
        if category == "ignore":
            continue
        prefix = "紧急邮件" if category == "urgent" else "新邮件"
        subject = (message.subject or "(无主题)").strip()
        sender = message.from_name or message.from_address or "未知发件人"
        reason = f" · {message.triage_reason}" if message.triage_reason else ""
        snippet = clean_text(message.snippet or message.body_text)
        body = f"{sender} · {snippet}{reason}"[:2000]
        db.add(
            Notification(
                user_id=user.id,
                title=f"{prefix}：{subject}"[:500],
                body=body,
                resource_type="email_thread" if message.thread_id else "email_message",
                resource_id=message.thread_id or message.id,
            )
        )
        created += 1
    if created:
        db.commit()
    return created


def refresh_attachment_content(
    db: Session, user: User, attachment_id: str
) -> Attachment | None:
    """Fetch missing attachment content from the source mailbox on demand."""
    settings = get_settings()
    attachment = db.get(Attachment, attachment_id)
    if attachment is None or attachment.content is not None:
        return attachment
    message = db.get(EmailMessage, attachment.message_id)
    if message is None:
        return attachment
    account = get_owned_account(db, user, attachment.account_id)
    connector = build_connector(account)
    fetch_message = getattr(connector, "fetch_message", None)
    if fetch_message is None:
        return attachment
    folder = db.get(MailboxFolder, message.folder_id) if message.folder_id else None
    folder_info = (
        FolderInfo(
            provider_folder_id=folder.provider_folder_id,
            name=folder.name,
            role=folder.role,
        )
        if folder is not None
        else FolderInfo(provider_folder_id="INBOX", name="INBOX", role="inbox")
    )
    context = account_context(account)
    original_credentials = dict(context.credentials)
    try:
        raw = fetch_message(context, folder_info, message.provider_message_id)
    finally:
        if context.credentials != original_credentials:
            account.credentials_encrypted = encrypt_credentials(context.credentials)
            db.commit()
    if raw is None:
        return attachment
    candidates = list(raw.attachments or [])
    chosen = None
    if attachment.provider_attachment_id:
        chosen = next(
            (
                item
                for item in candidates
                if item.provider_attachment_id == attachment.provider_attachment_id
            ),
            None,
        )
    if chosen is None:
        chosen = next(
            (item for item in candidates if item.filename == attachment.filename),
            None,
        )
    if chosen is None and len(candidates) == 1:
        chosen = candidates[0]
    if chosen is None or chosen.content is None:
        return attachment
    if len(chosen.content) > settings.max_attachment_bytes:
        attachment.extraction_error = "Attachment exceeds the size limit."
        db.commit()
        return attachment
    attachment.content = chosen.content
    attachment.size_bytes = len(chosen.content)
    attachment.sha256 = hashlib.sha256(chosen.content).hexdigest()
    attachment.mime_type = chosen.mime_type or attachment.mime_type
    attachment.scan_status = "pending"
    attachment.extraction_status = "pending"
    attachment.extraction_error = None
    db.commit()
    return attachment


def _auto_analyze_new_messages(
    db: Session, user: User, created_inbox: list[tuple[str, float]]
) -> dict[str, int]:
    settings = get_settings()
    result = {
        "auto_triaged": 0,
        "auto_summarized": 0,
        "tasks_created": 0,
        "events_created": 0,
    }
    if not settings.auto_analyze_new_messages or not created_inbox:
        return result
    max_messages = max(0, settings.auto_analyze_max_messages_per_sync)
    if max_messages == 0:
        return result

    from app.services import email_ai_service, extraction_service

    ordered = sorted(created_inbox, key=lambda item: item[1], reverse=True)[:max_messages]
    thread_ids: list[str] = []
    for message_id, _sent_ts in ordered:
        try:
            message = db.get(EmailMessage, message_id)
            if message is not None and message.thread_id and message.thread_id not in thread_ids:
                thread_ids.append(message.thread_id)
            email_ai_service.triage_message(db, user, message_id)
            result["auto_triaged"] += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(
                "auto_triage_failed",
                extra={"message_id": message_id, "error": str(exc)[:300]},
            )
        try:
            extracted = extraction_service.extract_message(db, user, message_id)
            result["tasks_created"] += len(extracted.get("tasks") or [])
            result["events_created"] += len(extracted.get("events") or [])
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(
                "auto_extract_failed",
                extra={"message_id": message_id, "error": str(exc)[:300]},
            )
    for thread_id in thread_ids:
        try:
            email_ai_service.summarize_thread(db, user, thread_id)
            result["auto_summarized"] += 1
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.warning(
                "auto_summarize_failed",
                extra={"thread_id": thread_id, "error": str(exc)[:300]},
            )
    return result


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
        "attachments_extracted": 0,
        "vectors_indexed": 0,
        "folders_synced": 0,
        "auto_triaged": 0,
        "auto_summarized": 0,
        "tasks_created": 0,
        "events_created": 0,
        "notifications_created": 0,
    }
    created_inbox: list[tuple[str, float]] = []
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
                    from app.services import vector_index_service

                    if vector_index_service.index_message(db, message) is not None:
                        counts["vectors_indexed"] += 1
                    if created:
                        counts["messages_created"] += 1
                        from app.services.rule_service import evaluate_rules_for_message

                        evaluate_rules_for_message(db, user, message)
                        if folder.role == "inbox":
                            sent_ts = (
                                ensure_utc(message.sent_at).timestamp()
                                if message.sent_at
                                else utc_now().timestamp()
                            )
                            created_inbox.append((message.id, sent_ts))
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
        db.commit()
        # Run attachment extraction/OCR and model analysis after the core sync
        # commit so failures never lose sync cursors or newly stored messages.
        counts["attachments_extracted"] = _auto_extract_attachments(
            db, user, account.id, created_inbox
        )
        from app.services import vector_index_service

        counts["vectors_indexed"] += vector_index_service.index_missing_for_account(
            db, account.id, limit=1000
        )
        db.commit()
        counts.update(_auto_analyze_new_messages(db, user, created_inbox))
        counts["notifications_created"] = _create_new_mail_notifications(
            db, user, created_inbox
        )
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
