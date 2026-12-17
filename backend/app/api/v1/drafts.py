"""Draft and outbox endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.p2 import (
    DraftCreateRequest,
    DraftResponse,
    DraftSubmitRequest,
    DraftSubmitResponse,
    DraftUpdateRequest,
    OutboxResponse,
)
from app.services import email_draft_service
from app.services.email_account_service import get_owned_account

router = APIRouter(prefix="/email", tags=["drafts"])


@router.post("/drafts", response_model=DraftResponse, status_code=201)
def create_draft(
    payload: DraftCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DraftResponse:
    draft = email_draft_service.create_draft(db, user, payload)
    return DraftResponse(**email_draft_service.serialize_draft(draft))


@router.get("/drafts", response_model=list[DraftResponse])
def list_drafts(
    limit: int = Query(default=50, ge=1, le=200),
    include_sent: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DraftResponse]:
    return [
        DraftResponse(**email_draft_service.serialize_draft(item))
        for item in email_draft_service.list_drafts(
            db, user, limit=limit, include_sent=include_sent
        )
    ]


@router.get("/drafts/{draft_id}", response_model=DraftResponse)
def get_draft(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DraftResponse:
    draft = email_draft_service.get_draft_owned(db, user, draft_id)
    return DraftResponse(**email_draft_service.serialize_draft(draft))


@router.patch("/drafts/{draft_id}", response_model=DraftResponse)
def update_draft(
    draft_id: str,
    payload: DraftUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DraftResponse:
    draft = email_draft_service.update_draft(db, user, draft_id, payload)
    return DraftResponse(**email_draft_service.serialize_draft(draft))


@router.delete("/drafts/{draft_id}", response_model=MessageResponse)
def delete_draft(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    email_draft_service.delete_draft(db, user, draft_id)
    return MessageResponse(message="Draft deleted.")


@router.get("/drafts/{draft_id}/preflight")
def draft_preflight(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    draft = email_draft_service.get_draft_owned(db, user, draft_id)
    account = get_owned_account(db, user, draft.account_id)
    warnings = email_draft_service.preflight_draft(db, user, account, draft)
    return {"draft_id": draft.id, "warnings": warnings}


@router.post("/drafts/{draft_id}/submit", response_model=DraftSubmitResponse)
def submit_draft(
    draft_id: str,
    payload: DraftSubmitRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DraftSubmitResponse:
    payload = payload or DraftSubmitRequest()
    result = email_draft_service.submit_draft(
        db,
        user,
        draft_id,
        idempotency_key=payload.idempotency_key,
        confirm_warnings=payload.confirm_warnings,
    )
    return DraftSubmitResponse(**result)


@router.get("/outbox", response_model=list[OutboxResponse])
def list_outbox(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OutboxResponse]:
    return [
        OutboxResponse(**email_draft_service.serialize_outbox(item))
        for item in email_draft_service.list_outbox(db, user, limit=limit)
    ]


@router.post("/outbox/{outbox_id}/retry", response_model=OutboxResponse)
def retry_outbox(
    outbox_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutboxResponse:
    item = email_draft_service.retry_outbox(db, user, outbox_id)
    return OutboxResponse(**email_draft_service.serialize_outbox(item))


@router.post("/outbox/process")
def process_outbox(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return email_draft_service.process_pending_outbox(db)
