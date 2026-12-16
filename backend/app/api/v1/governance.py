"""P3 governance endpoints: trash, deletion, retention, legal holds, audit export."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import (
    get_admin_user,
    get_compliance_user,
    get_current_user,
    get_legal_user,
)
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.p3 import (
    BatchDeleteRequest,
    HoldDecisionRequest,
    HoldReleaseRequest,
    LegalHoldCreateRequest,
    RetentionPolicyUpdateRequest,
    RetentionRunRequest,
    SecurityPolicyUpdateRequest,
    TrashMessageResponse,
)
from app.services import (
    audit_export_service,
    deletion_service,
    legal_hold_service,
    privacy_service,
    retention_service,
    security_policy_service,
)

router = APIRouter(tags=["governance"])
admin_router = APIRouter(prefix="/admin", tags=["admin-p3"])


@router.get("/trash", response_model=list[TrashMessageResponse])
def list_trash(
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TrashMessageResponse]:
    return [
        TrashMessageResponse(**item)
        for item in deletion_service.list_trash(db, user, limit=limit)
    ]


@router.delete("/email/messages/{message_id}", response_model=MessageResponse)
def trash_message(
    message_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    deletion_service.soft_delete_message(db, user, message_id)
    return MessageResponse(message="Message moved to trash.")


@router.post("/trash/{message_id}/restore", response_model=MessageResponse)
def restore_message(
    message_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    deletion_service.restore_message(db, user, message_id)
    return MessageResponse(message="Message restored.")


@router.delete("/trash/{message_id}", response_model=MessageResponse)
def permanently_delete_message(
    message_id: str,
    confirm: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not confirm:
        from app.core.exceptions import AppError

        raise AppError(
            "confirmation_required",
            "Permanent deletion requires confirm=true.",
            status_code=400,
        )
    deletion_service.delete_message_permanently(db, user, message_id)
    return MessageResponse(message="Message permanently deleted.")


@router.post("/trash/empty")
def empty_trash(
    confirm: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not confirm:
        from app.core.exceptions import AppError

        raise AppError(
            "confirmation_required",
            "Emptying trash requires confirm=true.",
            status_code=400,
        )
    return deletion_service.empty_trash(db, user)


@router.get("/me/export")
def export_my_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return privacy_service.export_user_data(db, user)


@router.get("/retention")
def my_retention_policy(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {
        "policy": retention_service.get_retention_policy(db),
        "note": "Retention windows are enforced by the enterprise administrator.",
    }


@admin_router.get("/retention-policy")
def get_retention_policy(
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return retention_service.get_retention_policy(db)


@admin_router.patch("/retention-policy")
def update_retention_policy(
    payload: RetentionPolicyUpdateRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return retention_service.update_retention_policy(
        db, admin, payload.model_dump(exclude_unset=True)
    )


@admin_router.post("/retention/run")
def run_retention(
    payload: RetentionRunRequest | None = None,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    payload = payload or RetentionRunRequest()
    result = retention_service.run_retention_cleanup(db, dry_run=payload.dry_run)
    return result


@admin_router.get("/deletion-jobs")
def list_deletion_jobs(
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return [
        deletion_service.serialize_job(job)
        for job in deletion_service.list_deletion_jobs(db, limit=limit)
    ]


@admin_router.post("/deletions/batch")
def admin_batch_delete(
    payload: BatchDeleteRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return deletion_service.admin_batch_delete(
        db,
        admin,
        payload.message_ids,
        confirm=payload.confirm,
        reason=payload.reason,
    )


@admin_router.get("/legal-holds")
def list_legal_holds(
    status: str | None = Query(default=None),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return [
        legal_hold_service.serialize(hold)
        for hold in legal_hold_service.list_holds(db, status=status)
    ]


@admin_router.post("/legal-holds", status_code=201)
def create_legal_hold(
    payload: LegalHoldCreateRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    hold = legal_hold_service.create_hold(db, admin, payload)
    return legal_hold_service.serialize(hold)


@admin_router.post("/legal-holds/{hold_id}/decision")
def decide_legal_hold(
    hold_id: str,
    payload: HoldDecisionRequest,
    reviewer: User = Depends(get_compliance_user),
    db: Session = Depends(get_db),
) -> dict:
    hold = legal_hold_service.decide_hold(
        db, reviewer, hold_id, approve=payload.approve, note=payload.note
    )
    return legal_hold_service.serialize(hold)


@admin_router.post("/legal-holds/{hold_id}/release-request")
def request_hold_release(
    hold_id: str,
    payload: HoldReleaseRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    hold = legal_hold_service.request_release(db, admin, hold_id, payload.reason)
    return legal_hold_service.serialize(hold)


@admin_router.post("/legal-holds/{hold_id}/release-decision")
def decide_hold_release(
    hold_id: str,
    payload: HoldDecisionRequest,
    legal_officer: User = Depends(get_legal_user),
    db: Session = Depends(get_db),
) -> dict:
    hold = legal_hold_service.decide_release(
        db, legal_officer, hold_id, approve=payload.approve
    )
    return legal_hold_service.serialize(hold)


@admin_router.get("/security-policy")
def get_security_policy(
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return security_policy_service.get_security_policy(db)


@admin_router.patch("/security-policy")
def update_security_policy(
    payload: SecurityPolicyUpdateRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return security_policy_service.update_security_policy(
        db, admin, payload.model_dump(exclude_unset=True)
    )


@admin_router.get("/tombstones")
def list_tombstones(
    limit: int = Query(default=200, ge=1, le=1000),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return [
        {
            "id": item.id,
            "target_type": item.target_type,
            "target_id": item.target_id,
            "reason": item.reason,
            "deleted_at": item.deleted_at,
        }
        for item in retention_service.list_tombstones(db, limit=limit)
    ]


@admin_router.get("/audit-logs/export")
def export_audit_logs(
    fmt: str = Query(default="jsonl", pattern="^(jsonl|csv)$"),
    action: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    limit: int = Query(default=5000, ge=1, le=50000),
    _admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> Response:
    def _parse(value: str | None) -> datetime | None:
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    content = audit_export_service.export_audit_logs(
        db,
        fmt=fmt,
        action=action,
        date_from=_parse(date_from),
        date_to=_parse(date_to),
        limit=limit,
    )
    media_type = "text/csv; charset=utf-8" if fmt == "csv" else "application/x-ndjson; charset=utf-8"
    extension = "csv" if fmt == "csv" else "jsonl"
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="audit-logs.{extension}"'
        },
    )
