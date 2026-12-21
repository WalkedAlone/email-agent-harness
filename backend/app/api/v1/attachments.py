"""Attachment text extraction and OCR endpoints."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.p2 import AttachmentExtractionResponse
from app.services import attachment_service

router = APIRouter(prefix="/email/attachments", tags=["attachments"])


@router.get("/{attachment_id}", response_model=AttachmentExtractionResponse)
def get_attachment(
    attachment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttachmentExtractionResponse:
    attachment, _message = attachment_service.get_attachment_owned(db, user, attachment_id)
    return AttachmentExtractionResponse(**attachment_service.serialize_attachment(attachment))


@router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    attachment, content = attachment_service.get_attachment_download(db, user, attachment_id)
    filename = quote(attachment.filename or "attachment")
    return Response(
        content=content,
        media_type=attachment.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Content-Length": str(len(content)),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{attachment_id}/extract", response_model=AttachmentExtractionResponse)
def extract_attachment(
    attachment_id: str,
    force: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttachmentExtractionResponse:
    attachment = attachment_service.extract_attachment(
        db, user, attachment_id, force=force
    )
    return AttachmentExtractionResponse(**attachment_service.serialize_attachment(attachment))


@router.get("/{attachment_id}/text", response_model=AttachmentExtractionResponse)
def get_attachment_text(
    attachment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AttachmentExtractionResponse:
    attachment, _message = attachment_service.get_attachment_owned(db, user, attachment_id)
    if attachment.extracted_text is None:
        attachment = attachment_service.extract_attachment(db, user, attachment_id)
    return AttachmentExtractionResponse(**attachment_service.serialize_attachment(attachment))
