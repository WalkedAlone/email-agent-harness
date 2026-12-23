"""Email vector index lifecycle and cosine retrieval."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.text import clean_text
from app.models.email import Attachment, EmailMessage
from app.models.retrieval import EmailEmbedding
from app.retrieval.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    cosine_similarity,
    embed_text,
)

MAX_EMBED_BODY_CHARS = 8000
MAX_EMBED_ATTACHMENT_CHARS = 12000


def _attachment_texts(db: Session, message_id: str) -> list[str]:
    return [
        clean_text(text)
        for text in db.scalars(
            select(Attachment.extracted_text).where(
                Attachment.message_id == message_id,
                Attachment.extracted_text.is_not(None),
            )
        ).all()
        if text
    ]


def build_embedding_text(message: EmailMessage, attachment_text: str = "") -> str:
    recipients = [
        *(message.to_addresses or []),
        *(message.cc_addresses or []),
    ]
    subject = clean_text(message.subject)
    parts = [
        # Give the subject extra weight in the vector space.
        subject,
        subject,
        clean_text(message.from_name),
        message.from_address or "",
        " ".join(clean_text(item) for item in recipients if item),
        " ".join(str(item) for item in (message.labels or []) if item),
        clean_text(message.snippet),
        clean_text(message.body_text)[:MAX_EMBED_BODY_CHARS],
        clean_text(attachment_text)[:MAX_EMBED_ATTACHMENT_CHARS],
    ]
    return "\n".join(part for part in parts if part)


def _content_hash(text: str) -> str:
    return hashlib.sha256(f"{EMBEDDING_MODEL}\n{text}".encode()).hexdigest()


def index_message(
    db: Session,
    message: EmailMessage,
    *,
    attachment_text: str | None = None,
) -> EmailEmbedding | None:
    """Create or update the vector index row for a message."""
    if message.deleted_at is not None:
        delete_message_embedding(db, message.id)
        return None
    if attachment_text is None:
        attachment_text = "\n\n".join(_attachment_texts(db, message.id))
    text = build_embedding_text(message, attachment_text)
    digest = _content_hash(text)
    existing = db.scalar(
        select(EmailEmbedding).where(EmailEmbedding.message_id == message.id)
    )
    if (
        existing is not None
        and existing.content_hash == digest
        and existing.model == EMBEDDING_MODEL
        and existing.dimensions == EMBEDDING_DIMENSIONS
    ):
        return existing
    vector = embed_text(text, dimensions=EMBEDDING_DIMENSIONS)
    if existing is None:
        existing = EmailEmbedding(
            message_id=message.id,
            account_id=message.account_id,
            content_hash=digest,
            model=EMBEDDING_MODEL,
            dimensions=EMBEDDING_DIMENSIONS,
            embedding=vector,
        )
        db.add(existing)
    else:
        existing.account_id = message.account_id
        existing.content_hash = digest
        existing.model = EMBEDDING_MODEL
        existing.dimensions = EMBEDDING_DIMENSIONS
        existing.embedding = vector
    db.flush()
    return existing


def index_message_by_id(
    db: Session,
    message_id: str,
    *,
    attachment_text: str | None = None,
) -> EmailEmbedding | None:
    message = db.get(EmailMessage, message_id)
    if message is None or message.deleted_at is not None:
        delete_message_embedding(db, message_id)
        return None
    return index_message(db, message, attachment_text=attachment_text)


def index_messages(db: Session, messages: Sequence[EmailMessage]) -> int:
    indexed = 0
    for message in messages:
        if message.deleted_at is not None:
            delete_message_embedding(db, message.id)
            continue
        index_message(db, message)
        indexed += 1
    return indexed


def index_missing_for_account(
    db: Session, account_id: str, *, limit: int = 500
) -> int:
    """Backfill embeddings for existing messages that predate the vector index."""
    existing_ids = select(EmailEmbedding.message_id).where(
        EmailEmbedding.account_id == account_id
    )
    messages = list(
        db.scalars(
            select(EmailMessage)
            .where(
                EmailMessage.account_id == account_id,
                EmailMessage.deleted_at.is_(None),
                EmailMessage.id.not_in(existing_ids),
            )
            .order_by(EmailMessage.sent_at.desc())
            .limit(max(1, limit))
        ).all()
    )
    for message in messages:
        index_message(db, message)
    return len(messages)


def index_missing_for_all_accounts(db: Session, *, limit_per_account: int = 5000) -> dict[str, int]:
    """Backfill missing embeddings across every mailbox account."""
    from app.models.email import EmailAccount

    accounts = list(db.scalars(select(EmailAccount)).all())
    indexed = 0
    for account in accounts:
        count = index_missing_for_account(db, account.id, limit=limit_per_account)
        indexed += count
        if count:
            db.flush()
    return {"accounts": len(accounts), "indexed": indexed}


def delete_message_embedding(db: Session, message_id: str) -> None:
    db.execute(delete(EmailEmbedding).where(EmailEmbedding.message_id == message_id))
    db.flush()


def delete_message_embeddings(db: Session, message_ids: Iterable[str]) -> int:
    ids = list(dict.fromkeys(item for item in message_ids if item))
    if not ids:
        return 0
    result = db.execute(delete(EmailEmbedding).where(EmailEmbedding.message_id.in_(ids)))
    db.flush()
    return int(result.rowcount or 0)


def vector_scores_for_messages(
    db: Session,
    messages: Sequence[EmailMessage],
    query: str,
) -> dict[str, float]:
    """Return cosine similarity for candidate messages that have an embedding."""
    if not messages or not query.strip():
        return {}
    query_vector = embed_text(query, dimensions=EMBEDDING_DIMENSIONS)
    if not any(query_vector):
        return {}
    message_ids = [message.id for message in messages]
    rows: list[EmailEmbedding] = []
    for start in range(0, len(message_ids), 500):
        chunk = message_ids[start : start + 500]
        rows.extend(
            db.scalars(
                select(EmailEmbedding).where(
                    EmailEmbedding.message_id.in_(chunk),
                    EmailEmbedding.model == EMBEDDING_MODEL,
                )
            ).all()
        )
    scores: dict[str, float] = {}
    for row in rows:
        if not row.embedding:
            continue
        score = cosine_similarity(query_vector, row.embedding)
        if score > 0:
            scores[row.message_id] = score
    return scores
