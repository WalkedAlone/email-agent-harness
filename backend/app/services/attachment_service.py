"""Attachment safety checks, text extraction and pluggable local OCR."""

from __future__ import annotations

import io
import logging
import re
import zipfile
from datetime import UTC, datetime, time
from pathlib import PurePosixPath
from types import SimpleNamespace
from typing import Any
from xml.etree import ElementTree

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.core.text import clean_text
from app.core.time import utc_now
from app.models.email import Attachment, EmailAccount, EmailMessage
from app.models.usage import UsageLedger
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.model_service import record_ocr_usage

logger = logging.getLogger(__name__)

TEXT_EXTENSIONS = {".txt", ".csv", ".md", ".json", ".html", ".htm", ".xml"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
OFFICE_EXTENSIONS = {".docx", ".xlsx", ".pptx"}
ALLOWED_EXTENSIONS = TEXT_EXTENSIONS | IMAGE_EXTENSIONS | OFFICE_EXTENSIONS | {".pdf"}
BLOCKED_EXTENSIONS = {
    ".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".js", ".vbs", ".scr",
    ".com", ".msi", ".jar", ".docm", ".xlsm", ".pptm", ".zip", ".rar", ".7z",
}
_MAGIC_SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".webp": (b"RIFF",),
    ".bmp": (b"BM",),
}


class AttachmentExtractionError(Exception):
    def __init__(self, message: str, status: str = "failed") -> None:
        super().__init__(message)
        self.status = status


def get_attachment_owned(db: Session, user: User, attachment_id: str) -> tuple[Attachment, EmailMessage]:
    attachment = db.get(Attachment, attachment_id)
    if attachment is None:
        raise NotFoundError("Attachment not found.", code="attachment_not_found")
    message = db.get(EmailMessage, attachment.message_id)
    if message is None:
        raise NotFoundError("Attachment message not found.", code="attachment_not_found")
    account = db.get(EmailAccount, attachment.account_id)
    if account is None or account.user_id != user.id:
        raise NotFoundError("Attachment not found.", code="attachment_not_found")
    return attachment, message


def _extension(filename: str) -> str:
    return PurePosixPath((filename or "").lower().replace("\\", "/")).suffix


def _scan_attachment(filename: str, content: bytes | None) -> tuple[str, str | None]:
    ext = _extension(filename)
    if ext in BLOCKED_EXTENSIONS:
        return "rejected", f"File type {ext or 'unknown'} is not allowed."
    if ext not in ALLOWED_EXTENSIONS:
        return "rejected", f"Unsupported attachment format: {ext or 'unknown'}."
    if content is None:
        return "metadata_only", "Attachment content is not available for scanning."
    if len(content) == 0:
        return "rejected", "Attachment is empty."
    if len(content) > get_settings().max_attachment_bytes:
        return "rejected", "Attachment exceeds the size limit."
    if content[:2] == b"MZ" or content[:4] == b"\x7fELF":
        return "rejected", "Executable content is not allowed."
    signatures = _MAGIC_SIGNATURES.get(ext)
    if signatures and not any(content.startswith(sig) for sig in signatures):
        return "rejected", "File content does not match its extension."
    return "clean", None


def _extract_text_file(content: bytes) -> str:
    for encoding in ("utf-8", "gb18030", "gbk", "latin-1"):
        try:
            return record_clean(content.decode(encoding))
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def record_clean(text: str) -> str:
    return clean_text(text)


def _extract_pdf(content: bytes, max_pages: int) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    page_count = len(reader.pages)
    if page_count > max_pages:
        raise AttachmentExtractionError(
            f"PDF has {page_count} pages, exceeding the {max_pages} page limit.", "failed"
        )
    parts: list[str] = []
    pages_without_text = 0
    for page in reader.pages:
        try:
            page_text = page.extract_text() or ""
        except Exception:
            page_text = ""
        if len(re.sub(r"\s+", "", page_text)) < 5:
            pages_without_text += 1
        parts.append(page_text)
    text = clean_text("\n".join(parts))
    if not text:
        raise AttachmentExtractionError("PDF has no embedded text and requires OCR.", "needs_ocr")
    if pages_without_text:
        raise AttachmentExtractionError(
            f"PDF has {pages_without_text} page(s) without embedded text and requires OCR.",
            "needs_ocr",
        )
    return text, page_count


def _extract_docx(content: bytes) -> tuple[str, int]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        xml_bytes = archive.read("word/document.xml")
    root = ElementTree.fromstring(xml_bytes)
    text = " ".join(part.strip() for part in root.itertext() if part.strip())
    return clean_text(text), 1


def _extract_xlsx(content: bytes) -> tuple[str, int]:
    parts: list[str] = []
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = archive.namelist()
        for name in names:
            if name.startswith("xl/sharedStrings") or name.startswith("xl/worksheets/"):
                if not name.endswith(".xml"):
                    continue
                root = ElementTree.fromstring(archive.read(name))
                parts.extend(part.strip() for part in root.itertext() if part.strip())
    return clean_text(" ".join(parts)), 1


def _extract_pptx(content: bytes) -> tuple[str, int]:
    parts: list[str] = []
    slides = 0
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for name in archive.namelist():
            if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                slides += 1
                root = ElementTree.fromstring(archive.read(name))
                parts.extend(part.strip() for part in root.itertext() if part.strip())
    return clean_text(" ".join(parts)), max(slides, 1)


def _ocr_quota_used_today(db: Session) -> int:
    today = utc_now().date()
    start = datetime.combine(today, time.min, tzinfo=UTC)
    return int(
        db.scalar(
            select(func.coalesce(func.sum(UsageLedger.ocr_pages), 0)).where(
                UsageLedger.task_type == "ocr",
                UsageLedger.created_at >= start,
            )
        )
        or 0
    )


def _extract_with_ocr(
    db: Session,
    *,
    user: User,
    attachment: Attachment,
    content: bytes,
    filename: str | None = None,
    mime_type: str | None = None,
) -> tuple[str, int]:
    settings = get_settings()
    if not settings.ocr_enabled or not settings.ocr_service_url:
        raise AttachmentExtractionError(
            "OCR service is not configured. Set HARNESS_OCR_SERVICE_URL.", "needs_ocr"
        )
    used = _ocr_quota_used_today(db)
    if used >= settings.ocr_daily_page_limit:
        raise AppError(
            "ocr_quota_exceeded",
            "Daily OCR page quota reached. Try again tomorrow or contact the administrator.",
            status_code=429,
        )
    try:
        response = httpx.post(
            f"{settings.ocr_service_url.rstrip('/')}/ocr",
            files={
                "file": (
                    filename or attachment.filename,
                    content,
                    mime_type or attachment.mime_type or "application/octet-stream",
                )
            },
            data={"language": "ch", "max_pages": str(settings.ocr_max_pages)},
            timeout=settings.ocr_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise AttachmentExtractionError(f"OCR service request failed: {exc}", "failed") from exc
    if response.status_code >= 400:
        raise AttachmentExtractionError(
            f"OCR service returned {response.status_code}: {response.text[:200]}", "failed"
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise AttachmentExtractionError("OCR service returned invalid JSON.", "failed") from exc
    pages = int(payload.get("pages", 1) or 1)
    if pages > settings.ocr_max_pages:
        raise AttachmentExtractionError(
            f"OCR page count {pages} exceeds limit {settings.ocr_max_pages}.", "failed"
        )
    remaining = settings.ocr_daily_page_limit - used
    if pages > remaining:
        raise AppError(
            "ocr_quota_exceeded",
            "Daily OCR page quota would be exceeded by this document.",
            status_code=429,
        )
    text = clean_text(str(payload.get("text", "")))
    record_ocr_usage(
        db,
        user=user,
        account_id=attachment.account_id,
        pages=pages,
        provider=str(payload.get("provider", "local-ocr")),
        model=str(payload.get("model", "paddleocr")),
    )
    return text, pages


def _extract_image(
    db: Session,
    *,
    user: User,
    attachment: Attachment,
    content: bytes,
) -> tuple[str, int]:
    return _extract_with_ocr(
        db,
        user=user,
        attachment=attachment,
        content=content,
        mime_type=attachment.mime_type or "image/png",
    )


def _extract_pdf_with_ocr(
    db: Session,
    *,
    user: User,
    attachment: Attachment,
    content: bytes,
) -> tuple[str, int]:
    return _extract_with_ocr(
        db,
        user=user,
        attachment=attachment,
        content=content,
        mime_type="application/pdf",
    )


def extract_content_text(
    db: Session,
    *,
    user: User,
    filename: str,
    mime_type: str,
    content: bytes,
    account_id: str | None = None,
) -> tuple[str, int, str, str | None]:
    """Extract text from arbitrary uploaded bytes using the attachment pipeline."""
    settings = get_settings()
    scan_status, scan_error = _scan_attachment(filename, content)
    if scan_error:
        status = "rejected" if scan_status == "rejected" else "no_content"
        return "", 0, status, scan_error
    ext = _extension(filename)
    proxy = SimpleNamespace(account_id=account_id, filename=filename, mime_type=mime_type)
    try:
        if ext in TEXT_EXTENSIONS:
            text, pages = _extract_text_file(content), 1
        elif ext == ".pdf":
            try:
                text, pages = _extract_pdf(content, settings.ocr_max_pages)
            except AttachmentExtractionError as exc:
                if exc.status != "needs_ocr":
                    raise
                text, pages = _extract_with_ocr(
                    db,
                    user=user,
                    attachment=proxy,  # type: ignore[arg-type]
                    content=content,
                )
                if not text:
                    raise AttachmentExtractionError(
                        "OCR service returned no text for the PDF.", "needs_ocr"
                    ) from exc
        elif ext == ".docx":
            text, pages = _extract_docx(content)
        elif ext == ".xlsx":
            text, pages = _extract_xlsx(content)
        elif ext == ".pptx":
            text, pages = _extract_pptx(content)
        elif ext in IMAGE_EXTENSIONS:
            text, pages = _extract_image(
                db,
                user=user,
                attachment=proxy,  # type: ignore[arg-type]
                content=content,
            )
        else:
            raise AttachmentExtractionError(
                "Unsupported file format for AI reading.", "unsupported"
            )
        truncated = text[: settings.attachment_extract_chars]
        return truncated, pages, "extracted" if truncated else "empty", None
    except AppError:
        raise
    except AttachmentExtractionError as exc:
        return "", 0, exc.status, str(exc)[:1000]
    except (zipfile.BadZipFile, ElementTree.ParseError, ValueError, OSError) as exc:
        return "", 0, "failed", str(exc)[:1000]


def extract_attachment(
    db: Session,
    user: User,
    attachment_id: str,
    *,
    force: bool = False,
) -> Attachment:
    settings = get_settings()
    attachment, _message = get_attachment_owned(db, user, attachment_id)
    if not force and attachment.extracted_text and attachment.extraction_status == "extracted":
        return attachment
    fetch_error: str | None = None
    if attachment.content is None and attachment.extraction_status != "rejected":
        try:
            from app.services import email_sync_service

            refreshed = email_sync_service.refresh_attachment_content(db, user, attachment.id)
            if refreshed is not None:
                attachment = refreshed
        except Exception as exc:  # noqa: BLE001
            fetch_error = str(exc)[:300]
            logger.warning(
                "attachment_content_fetch_failed",
                extra={"attachment_id": attachment.id, "error": fetch_error},
            )
    scan_status, scan_error = _scan_attachment(attachment.filename, attachment.content)
    if attachment.content is None and scan_error and fetch_error:
        scan_error = f"{scan_error} (fetch failed: {fetch_error})"
    attachment.scan_status = scan_status
    if scan_error:
        attachment.extraction_status = "rejected" if scan_status == "rejected" else "no_content"
        attachment.extraction_error = scan_error
        attachment.extracted_at = utc_now()
        db.commit()
        return attachment
    assert attachment.content is not None
    ext = _extension(attachment.filename)
    try:
        if ext in TEXT_EXTENSIONS:
            text, pages = _extract_text_file(attachment.content), 1
        elif ext == ".pdf":
            try:
                text, pages = _extract_pdf(attachment.content, settings.ocr_max_pages)
            except AttachmentExtractionError as exc:
                if exc.status != "needs_ocr":
                    raise
                text, pages = _extract_pdf_with_ocr(
                    db, user=user, attachment=attachment, content=attachment.content
                )
                if not text:
                    raise AttachmentExtractionError(
                        "OCR service returned no text for the PDF.", "needs_ocr"
                    ) from exc
        elif ext == ".docx":
            text, pages = _extract_docx(attachment.content)
        elif ext == ".xlsx":
            text, pages = _extract_xlsx(attachment.content)
        elif ext == ".pptx":
            text, pages = _extract_pptx(attachment.content)
        elif ext in IMAGE_EXTENSIONS:
            text, pages = _extract_image(db, user=user, attachment=attachment, content=attachment.content)
        else:
            raise AttachmentExtractionError("Unsupported attachment format.", "unsupported")
        truncated = text[: settings.attachment_extract_chars]
        attachment.extracted_text = truncated
        attachment.page_count = pages
        attachment.extraction_status = "extracted" if truncated else "empty"
        attachment.extraction_error = None
        attachment.extracted_at = utc_now()
        record_audit(
            db,
            "email.attachment_extracted",
            actor=user,
            resource_type="attachment",
            resource_id=attachment.id,
            details={"mime_type": attachment.mime_type, "pages": pages, "chars": len(truncated)},
        )
        try:
            from app.services import vector_index_service

            vector_index_service.index_message_by_id(db, attachment.message_id)
        except Exception:  # noqa: BLE001
            pass
    except AppError:
        db.commit()
        raise
    except AttachmentExtractionError as exc:
        attachment.extraction_status = exc.status
        attachment.extraction_error = str(exc)[:1000]
        attachment.extracted_at = utc_now()
        record_audit(
            db,
            "email.attachment_extraction_failed",
            actor=user,
            resource_type="attachment",
            resource_id=attachment.id,
            details={"status": exc.status, "error": str(exc)[:500]},
        )
    except (zipfile.BadZipFile, ElementTree.ParseError, ValueError, OSError) as exc:
        attachment.extraction_status = "failed"
        attachment.extraction_error = str(exc)[:1000]
        attachment.extracted_at = utc_now()
    db.commit()
    return attachment


def get_attachment_download(
    db: Session, user: User, attachment_id: str
) -> tuple[Attachment, bytes]:
    attachment, _message = get_attachment_owned(db, user, attachment_id)
    if attachment.content is None:
        try:
            from app.services import email_sync_service

            refreshed = email_sync_service.refresh_attachment_content(db, user, attachment.id)
            if refreshed is not None:
                attachment = refreshed
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "attachment_download_fetch_failed",
                extra={"attachment_id": attachment.id, "error": str(exc)[:300]},
            )
    if attachment.content is None:
        raise AppError(
            "attachment_content_unavailable",
            "Attachment content is not available. It may be metadata-only, expired, or still downloading from the mailbox.",
            status_code=404,
        )
    content = bytes(attachment.content)
    record_audit(
        db,
        "email.attachment_downloaded",
        actor=user,
        resource_type="attachment",
        resource_id=attachment.id,
        details={"filename": attachment.filename, "size_bytes": len(content)},
    )
    db.commit()
    return attachment, content


def serialize_attachment(attachment: Attachment) -> dict[str, Any]:
    return {
        "id": attachment.id,
        "filename": attachment.filename,
        "mime_type": attachment.mime_type,
        "size_bytes": attachment.size_bytes,
        "scan_status": attachment.scan_status,
        "extraction_status": attachment.extraction_status,
        "page_count": attachment.page_count,
        "extracted_text": attachment.extracted_text,
        "extraction_error": attachment.extraction_error,
    }
