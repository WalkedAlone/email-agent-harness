"""Unified inbox, thread detail and hybrid email search services."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.text import clean_snippet, clean_text
from app.core.time import ensure_utc
from app.models.email import Attachment, EmailAccount, EmailMessage, EmailThread, MailboxFolder
from app.models.user import User
from app.retrieval.hybrid import hybrid_search
from app.services import vector_index_service
from app.services.email_account_service import list_accounts


def _message_summary(message: EmailMessage, account_email: str | None) -> dict[str, Any]:
    return {
        "id": message.id,
        "account_id": message.account_id,
        "account_email": account_email,
        "thread_id": message.thread_id,
        "folder_id": message.folder_id,
        "provider_message_id": message.provider_message_id,
        "from_address": message.from_address,
        "from_name": message.from_name,
        "to_addresses": list(message.to_addresses or []),
        "subject": clean_snippet(message.subject, 500),
        "snippet": clean_snippet(message.snippet, 240),
        "sent_at": message.sent_at,
        "is_read": message.is_read,
        "is_important": message.is_important,
        "has_attachments": message.has_attachments,
        "labels": list(message.labels or []),
        "triage_category": message.triage_category,
        "triage_reason": message.triage_reason,
        "triage_confidence": message.triage_confidence,
        "created_at": message.created_at,
    }


def _message_detail(
    message: EmailMessage,
    account_email: str | None,
    attachments: list[Attachment],
) -> dict[str, Any]:
    data = _message_summary(message, account_email)
    data.update(
        {
            "cc_addresses": list(message.cc_addresses or []),
            "bcc_addresses": list(message.bcc_addresses or []),
            "body_text": clean_text(message.body_text),
            "body_html": message.body_html,
            "rfc_message_id": message.rfc_message_id,
            "in_reply_to": message.in_reply_to,
            "references": list(message.references or []),
            "flags": list(message.flags or []),
            "attachments": [
                {
                    "id": item.id,
                    "filename": item.filename,
                    "mime_type": item.mime_type,
                    "size_bytes": item.size_bytes,
                    "scan_status": item.scan_status,
                    "extraction_status": item.extraction_status,
                    "page_count": item.page_count,
                    "extracted_text": item.extracted_text,
                    "extraction_error": item.extraction_error,
                }
                for item in attachments
            ],
        }
    )
    return data


def resolve_accounts(
    db: Session,
    user: User,
    scope: str = "all",
    account_ids: list[str] | None = None,
) -> list[EmailAccount]:
    accounts = list_accounts(db, user)
    if scope == "all":
        return accounts
    if scope == "primary":
        primary = next((item for item in accounts if item.is_primary), None)
        return [primary] if primary else accounts[:1]
    if scope == "selected":
        if not account_ids:
            raise AppError(
                "account_ids_required",
                "account_ids is required when scope is 'selected'.",
                status_code=400,
            )
        by_id = {item.id: item for item in accounts}
        selected: list[EmailAccount] = []
        for account_id in account_ids:
            if account_id not in by_id:
                raise AppError(
                    "invalid_account_scope",
                    "One or more selected email accounts are not owned by the current user.",
                    status_code=403,
                )
            account = by_id[account_id]
            if account not in selected:
                selected.append(account)
        return selected
    raise AppError("invalid_scope", "scope must be primary, selected or all.", status_code=400)


def _filter_owned_accounts(db: Session, user: User, account_ids: list[str] | None) -> list[EmailAccount]:
    accounts = list_accounts(db, user)
    if not account_ids:
        return accounts
    by_id = {item.id: item for item in accounts}
    selected: list[EmailAccount] = []
    for account_id in account_ids:
        if account_id not in by_id:
            raise AppError(
                "invalid_account_scope",
                "One or more selected email accounts are not owned by the current user.",
                status_code=403,
            )
        selected.append(by_id[account_id])
    return selected


def list_folders(
    db: Session,
    user: User,
    account_ids: list[str] | None = None,
) -> list[MailboxFolder]:
    accounts = _filter_owned_accounts(db, user, account_ids)
    ids = [account.id for account in accounts]
    if not ids:
        return []
    return list(
        db.scalars(
            select(MailboxFolder)
            .where(MailboxFolder.account_id.in_(ids))
            .order_by(MailboxFolder.account_id, MailboxFolder.role, MailboxFolder.name)
        ).all()
    )


def get_thread_owned(db: Session, user: User, thread_id: str) -> tuple[EmailThread, EmailAccount]:
    thread = db.get(EmailThread, thread_id)
    if thread is None:
        raise NotFoundError("Thread not found.", code="thread_not_found")
    account = db.get(EmailAccount, thread.account_id)
    if account is None or account.user_id != user.id:
        raise NotFoundError("Thread not found.", code="thread_not_found")
    return thread, account


def get_message_owned(db: Session, user: User, message_id: str) -> tuple[EmailMessage, EmailAccount]:
    message = db.get(EmailMessage, message_id)
    if message is None:
        raise NotFoundError("Message not found.", code="message_not_found")
    account = db.get(EmailAccount, message.account_id)
    if account is None or account.user_id != user.id:
        raise NotFoundError("Message not found.", code="message_not_found")
    return message, account


def list_threads(
    db: Session,
    user: User,
    *,
    account_ids: list[str] | None = None,
    unread: bool | None = None,
    important: bool | None = None,
    has_attachments: bool | None = None,
    label: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    accounts = _filter_owned_accounts(db, user, account_ids)
    ids = [account.id for account in accounts]
    if not ids:
        return []
    account_by_id = {account.id: account for account in accounts}
    stmt = select(EmailThread).where(EmailThread.account_id.in_(ids))
    if unread is not None:
        unread_thread_ids = select(EmailMessage.thread_id).where(
            EmailMessage.account_id.in_(ids),
            EmailMessage.thread_id.is_not(None),
            EmailMessage.is_read.is_(False),
        )
        if unread:
            stmt = stmt.where(EmailThread.id.in_(unread_thread_ids))
        else:
            stmt = stmt.where(EmailThread.id.not_in(unread_thread_ids))
    if important is True:
        important_thread_ids = select(EmailMessage.thread_id).where(
            EmailMessage.account_id.in_(ids),
            EmailMessage.thread_id.is_not(None),
            EmailMessage.is_important.is_(True),
        )
        stmt = stmt.where(EmailThread.id.in_(important_thread_ids))
    if has_attachments is True:
        attachment_thread_ids = select(EmailMessage.thread_id).where(
            EmailMessage.account_id.in_(ids),
            EmailMessage.thread_id.is_not(None),
            EmailMessage.has_attachments.is_(True),
        )
        stmt = stmt.where(EmailThread.id.in_(attachment_thread_ids))
    stmt = stmt.order_by(EmailThread.last_message_at.desc(), EmailThread.created_at.desc())
    threads = list(db.scalars(stmt.limit(500 if label else limit + offset)).all())
    items: list[dict[str, Any]] = []
    for thread in threads:
        latest_message = db.scalar(
            select(EmailMessage)
            .where(
                EmailMessage.thread_id == thread.id,
                EmailMessage.deleted_at.is_(None),
            )
            .order_by(EmailMessage.sent_at.desc(), EmailMessage.created_at.desc())
            .limit(1)
        )
        if latest_message is None:
            continue
        if label and latest_message is not None:
            labels = {str(item).lower() for item in (latest_message.labels or [])}
            if label.lower() not in labels:
                continue
        account = account_by_id.get(thread.account_id)
        account_email = account.email_address if account else None
        unread_count = int(
            db.scalar(
                select(func.count())
                .select_from(EmailMessage)
                .where(
                    EmailMessage.thread_id == thread.id,
                    EmailMessage.deleted_at.is_(None),
                    EmailMessage.is_read.is_(False),
                )
            )
            or 0
        )
        visible_count = int(
            db.scalar(
                select(func.count())
                .select_from(EmailMessage)
                .where(
                    EmailMessage.thread_id == thread.id,
                    EmailMessage.deleted_at.is_(None),
                )
            )
            or 0
        )
        thread_has_attachments = bool(
            db.scalar(
                select(func.count())
                .select_from(EmailMessage)
                .where(
                    EmailMessage.thread_id == thread.id,
                    EmailMessage.deleted_at.is_(None),
                    EmailMessage.has_attachments.is_(True),
                )
            )
            or 0
        )
        items.append(
            {
                "id": thread.id,
                "account_id": thread.account_id,
                "account_email": account_email,
                "provider_thread_id": thread.provider_thread_id,
                "subject": latest_message.subject if latest_message else thread.subject_norm,
                "message_count": visible_count,
                "unread_count": unread_count,
                "has_attachments": thread_has_attachments,
                "last_message_at": thread.last_message_at,
                "summary": thread.summary,
                "summary_updated_at": thread.summary_updated_at,
                "latest_message": (
                    _message_summary(latest_message, account_email) if latest_message else None
                ),
            }
        )
    if label:
        return items[offset : offset + limit]
    return items


def mark_thread_read(db: Session, user: User, thread_id: str) -> dict[str, Any]:
    thread, _account = get_thread_owned(db, user, thread_id)
    messages = list(
        db.scalars(
            select(EmailMessage).where(
                EmailMessage.thread_id == thread.id,
                EmailMessage.deleted_at.is_(None),
            )
        ).all()
    )
    marked = 0
    touched_folder_ids: set[str] = set()
    for message in messages:
        if message.folder_id:
            touched_folder_ids.add(message.folder_id)
        if message.is_read:
            continue
        message.is_read = True
        marked += 1
        flags = list(message.flags or [])
        if "\\Seen" not in flags:
            flags.append("\\Seen")
            message.flags = flags
    for folder_id in touched_folder_ids:
        folder = db.get(MailboxFolder, folder_id)
        if folder is None:
            continue
        folder.unread_count = int(
            db.scalar(
                select(func.count())
                .select_from(EmailMessage)
                .where(
                    EmailMessage.folder_id == folder.id,
                    EmailMessage.deleted_at.is_(None),
                    EmailMessage.is_read.is_(False),
                )
            )
            or 0
        )
    db.commit()
    return {
        "thread_id": thread.id,
        "marked_read": marked,
        "unread_count": 0,
    }


def get_thread_detail(db: Session, user: User, thread_id: str) -> dict[str, Any]:
    thread, account = get_thread_owned(db, user, thread_id)
    messages = list(
        db.scalars(
            select(EmailMessage)
            .where(
                EmailMessage.thread_id == thread.id,
                EmailMessage.deleted_at.is_(None),
            )
            .order_by(EmailMessage.sent_at.asc(), EmailMessage.created_at.asc())
        ).all()
    )
    message_ids = [message.id for message in messages]
    attachments_by_message: dict[str, list[Attachment]] = {}
    if message_ids:
        for attachment in db.scalars(
            select(Attachment).where(Attachment.message_id.in_(message_ids))
        ).all():
            attachments_by_message.setdefault(attachment.message_id, []).append(attachment)
    return {
        "id": thread.id,
        "account_id": thread.account_id,
        "account_email": account.email_address,
        "provider_thread_id": thread.provider_thread_id,
        "subject": messages[-1].subject if messages else thread.subject_norm,
        "message_count": thread.message_count,
        "last_message_at": thread.last_message_at,
        "summary": thread.summary,
        "summary_updated_at": thread.summary_updated_at,
        "messages": [
            _message_detail(
                message,
                account.email_address,
                attachments_by_message.get(message.id, []),
            )
            for message in messages
        ],
    }


def list_messages(
    db: Session,
    user: User,
    *,
    account_ids: list[str] | None = None,
    folder_id: str | None = None,
    thread_id: str | None = None,
    unread: bool | None = None,
    important: bool | None = None,
    has_attachments: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    accounts = _filter_owned_accounts(db, user, account_ids)
    ids = [account.id for account in accounts]
    if not ids:
        return []
    account_by_id = {account.id: account for account in accounts}
    stmt = select(EmailMessage).where(
        EmailMessage.account_id.in_(ids),
        EmailMessage.deleted_at.is_(None),
    )
    if folder_id:
        stmt = stmt.where(EmailMessage.folder_id == folder_id)
    if thread_id:
        stmt = stmt.where(EmailMessage.thread_id == thread_id)
    if unread is not None:
        stmt = stmt.where(EmailMessage.is_read.is_(not unread))
    if important is not None:
        stmt = stmt.where(EmailMessage.is_important.is_(important))
    if has_attachments is not None:
        stmt = stmt.where(EmailMessage.has_attachments.is_(has_attachments))
    if date_from is not None:
        stmt = stmt.where(EmailMessage.sent_at >= ensure_utc(date_from))
    if date_to is not None:
        stmt = stmt.where(EmailMessage.sent_at <= ensure_utc(date_to))
    stmt = stmt.order_by(EmailMessage.sent_at.desc(), EmailMessage.created_at.desc())
    messages = list(db.scalars(stmt.offset(offset).limit(limit)).all())
    return [
        _message_summary(message, account_by_id.get(message.account_id).email_address if account_by_id.get(message.account_id) else None)
        for message in messages
    ]


def _candidate_messages(
    db: Session,
    accounts: list[EmailAccount],
    *,
    folder_role: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    unread: bool | None = None,
    has_attachments: bool | None = None,
) -> list[EmailMessage]:
    ids = [account.id for account in accounts]
    if not ids:
        return []
    stmt = select(EmailMessage).where(
        EmailMessage.account_id.in_(ids),
        EmailMessage.deleted_at.is_(None),
    )
    if folder_role:
        stmt = stmt.join(MailboxFolder, EmailMessage.folder_id == MailboxFolder.id).where(
            MailboxFolder.role == folder_role
        )
    if date_from is not None:
        stmt = stmt.where(EmailMessage.sent_at >= ensure_utc(date_from))
    if date_to is not None:
        stmt = stmt.where(EmailMessage.sent_at <= ensure_utc(date_to))
    if unread is True:
        stmt = stmt.where(EmailMessage.is_read.is_(False))
    elif unread is False:
        stmt = stmt.where(EmailMessage.is_read.is_(True))
    if has_attachments is not None:
        stmt = stmt.where(EmailMessage.has_attachments.is_(has_attachments))
    stmt = stmt.order_by(EmailMessage.sent_at.desc()).limit(5000)
    return list(db.scalars(stmt).all())


def _message_fields(message: EmailMessage, attachment_text: str = "") -> dict[str, str]:
    recipients = [
        *(message.to_addresses or []),
        *(message.cc_addresses or []),
    ]
    return {
        "subject": clean_text(message.subject),
        "from": " ".join(
            value
            for value in (clean_text(message.from_name), message.from_address or "")
            if value
        ),
        "to": " ".join(clean_text(item) for item in recipients if item),
        "labels": " ".join(str(item) for item in (message.labels or []) if item),
        "snippet": clean_text(message.snippet),
        "body": clean_text(message.body_text),
        "attachments": clean_text(attachment_text),
    }


def _message_document(message: EmailMessage, attachment_text: str = "") -> str:
    return "\n".join(_message_fields(message, attachment_text).values())


def search_messages(
    db: Session,
    user: User,
    *,
    query: str,
    scope: str = "primary",
    account_ids: list[str] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    folder_role: str | None = None,
    unread: bool | None = None,
    has_attachments: bool | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    accounts = resolve_accounts(db, user, scope, account_ids)
    if not accounts:
        return {"query": query, "scope": scope, "results": [], "total": 0}
    account_by_id = {account.id: account for account in accounts}
    messages = _candidate_messages(
        db,
        accounts,
        folder_role=folder_role,
        date_from=date_from,
        date_to=date_to,
        unread=unread,
        has_attachments=has_attachments,
    )
    if not messages:
        return {"query": query, "scope": scope, "results": [], "total": 0}
    attachment_texts: dict[str, str] = {}
    message_ids = [message.id for message in messages]
    for chunk_start in range(0, len(message_ids), 500):
        chunk = message_ids[chunk_start : chunk_start + 500]
        for message_id, text in db.execute(
            select(Attachment.message_id, Attachment.extracted_text).where(
                Attachment.message_id.in_(chunk),
                Attachment.extracted_text.is_not(None),
            )
        ).all():
            if text:
                attachment_texts[message_id] = (attachment_texts.get(message_id, "") + "\n" + text)[:20000]
    documents = [
        _message_fields(message, attachment_texts.get(message.id, ""))
        for message in messages
    ]
    vector_scores = vector_index_service.vector_scores_for_messages(db, messages, query)
    vector_by_index = {
        index: vector_scores[message.id]
        for index, message in enumerate(messages)
        if message.id in vector_scores
    }
    hybrid_hits = hybrid_search(
        documents,
        query,
        limit,
        bm25_weight=0.35,
        keyword_weight=0.30,
        ngram_weight=0.10,
        vector_weight=0.25,
        vector_scores=vector_by_index or None,
    )
    hits: list[tuple[int, float]] = [
        (hit.doc_id, hit.score) for hit in hybrid_hits
    ]
    if not hits:
        needle = query.strip().lower()
        fallback = [
            (index_value, 0.0)
            for index_value, fields in enumerate(documents)
            if needle and needle in "\n".join(fields.values()).lower()
        ][:limit]
        hits = fallback
    results: list[dict[str, Any]] = []
    for message_index, score in hits:
        if message_index < 0 or message_index >= len(messages):
            continue
        message = messages[message_index]
        account = account_by_id.get(message.account_id)
        snippet = clean_snippet(message.snippet or message.body_text, 240)
        citation = f"/inbox/thread/{message.thread_id}?message={message.id}"
        results.append(
            {
                "message_id": message.id,
                "thread_id": message.thread_id,
                "account_id": message.account_id,
                "account_email": account.email_address if account else None,
                "subject": message.subject,
                "from_address": message.from_address,
                "sent_at": message.sent_at,
                "snippet": snippet,
                "score": round(float(score), 6),
                "citation": citation,
            }
        )
    return {"query": query, "scope": scope, "results": results, "total": len(results)}
