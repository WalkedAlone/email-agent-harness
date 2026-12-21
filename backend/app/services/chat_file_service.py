"""User chat file library: uploads, extraction and reference resolution."""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import PurePosixPath
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.models.chat import ChatFile
from app.models.user import User
from app.services import attachment_service
from app.services.audit_service import record_audit

_BLOCKED_EXTENSIONS = {
    ".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".vbs", ".scr",
    ".com", ".msi", ".jar", ".js", ".jse", ".wsf", ".lnk",
}


def _sanitize_filename(filename: str | None) -> str:
    raw = str(filename or "").replace("\\", "/")
    name = PurePosixPath(raw).name.strip()
    return (name or "file")[:500]


def _guess_mime(filename: str, content_type: str | None) -> str:
    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized and normalized != "application/octet-stream":
        return normalized[:255]
    guessed, _encoding = mimetypes.guess_type(filename)
    return (guessed or "application/octet-stream")[:255]


def serialize_chat_file(file: ChatFile) -> dict[str, Any]:
    return {
        "id": file.id,
        "filename": file.filename,
        "mime_type": file.mime_type,
        "size_bytes": file.size_bytes,
        "sha256": file.sha256 or "",
        "source": file.source or "upload",
        "extraction_status": file.extraction_status,
        "extraction_error": file.extraction_error,
        "page_count": file.page_count,
        "text_chars": len(file.extracted_text or ""),
        "created_at": file.created_at,
        "updated_at": file.updated_at,
    }


def file_snapshot(file: ChatFile) -> dict[str, Any]:
    return {
        "id": file.id,
        "filename": file.filename,
        "mime_type": file.mime_type,
        "size_bytes": file.size_bytes,
        "source": file.source or "upload",
        "extraction_status": file.extraction_status,
        "page_count": file.page_count,
        "text_chars": len(file.extracted_text or ""),
    }


def get_chat_file_owned(db: Session, user: User, file_id: str) -> ChatFile:
    file = db.get(ChatFile, file_id)
    if file is None or file.user_id != user.id:
        raise NotFoundError("File not found.", code="chat_file_not_found")
    return file


def list_chat_files(
    db: Session, user: User, *, q: str | None = None, limit: int = 100
) -> list[ChatFile]:
    stmt = select(ChatFile).where(ChatFile.user_id == user.id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            ChatFile.filename.ilike(pattern) | ChatFile.extracted_text.ilike(pattern)
        )
    return list(
        db.scalars(
            stmt.order_by(ChatFile.updated_at.desc()).limit(max(1, min(limit, 200)))
        ).all()
    )


def create_chat_file(
    db: Session,
    user: User,
    *,
    filename: str | None,
    content_type: str | None,
    content: bytes,
    source: str = "upload",
) -> ChatFile:
    settings = get_settings()
    data = bytes(content or b"")
    safe_name = _sanitize_filename(filename)
    extension = PurePosixPath(safe_name.lower()).suffix
    if not data:
        raise AppError("file_empty", "File is empty.", status_code=400)
    if len(data) > settings.max_attachment_bytes:
        raise AppError(
            "file_too_large",
            f"File exceeds the {settings.max_attachment_bytes} byte limit.",
            status_code=413,
        )
    if extension in _BLOCKED_EXTENSIONS or data[:2] == b"MZ" or data[:4] == b"\x7fELF":
        raise AppError(
            "file_type_blocked",
            "Executable files are not allowed.",
            status_code=400,
        )
    mime_type = _guess_mime(safe_name, content_type)
    text, pages, status, error = attachment_service.extract_content_text(
        db,
        user=user,
        filename=safe_name,
        mime_type=mime_type,
        content=data,
        account_id=None,
    )
    if status == "unsupported":
        raise AppError(
            "unsupported_file_type",
            error or "This file type cannot be read for AI chat.",
            status_code=400,
        )
    if status == "rejected":
        raise AppError(
            "file_rejected",
            error or "This file is not allowed.",
            status_code=400,
        )
    file = ChatFile(
        user_id=user.id,
        filename=safe_name,
        mime_type=mime_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        content=data,
        extracted_text=text or None,
        extraction_status=status,
        extraction_error=error,
        page_count=pages,
        source=source,
    )
    db.add(file)
    db.flush()
    record_audit(
        db,
        "chat.file_uploaded",
        actor=user,
        resource_type="chat_file",
        resource_id=file.id,
        details={
            "filename": safe_name,
            "size_bytes": len(data),
            "extraction_status": status,
            "source": source,
        },
    )
    db.commit()
    db.refresh(file)
    return file


def delete_chat_file(db: Session, user: User, file_id: str) -> None:
    file = get_chat_file_owned(db, user, file_id)
    filename = file.filename
    db.delete(file)
    record_audit(
        db,
        "chat.file_deleted",
        actor=user,
        resource_type="chat_file",
        resource_id=file_id,
        details={"filename": filename},
    )
    db.commit()


def get_chat_file_download(db: Session, user: User, file_id: str) -> tuple[ChatFile, bytes]:
    file = get_chat_file_owned(db, user, file_id)
    if file.content is None:
        raise AppError(
            "file_content_unavailable",
            "File content is not available.",
            status_code=404,
        )
    return file, bytes(file.content)


def resolve_referenced_files(
    db: Session, user: User, file_ids: list[str] | None, *, limit: int = 10
) -> list[ChatFile]:
    ids = list(dict.fromkeys(item for item in (file_ids or []) if item))
    if len(ids) > limit:
        raise AppError(
            "too_many_reference_files",
            f"At most {limit} files can be referenced in one conversation turn.",
            status_code=400,
        )
    if not ids:
        return []
    files = list(
        db.scalars(
            select(ChatFile).where(
                ChatFile.user_id == user.id,
                ChatFile.id.in_(ids),
            )
        ).all()
    )
    by_id = {item.id: item for item in files}
    missing = [item for item in ids if item not in by_id]
    if missing:
        raise NotFoundError("Referenced file not found.", code="referenced_file_not_found")
    return [by_id[item] for item in ids]
