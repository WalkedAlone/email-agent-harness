"""Legal hold request, approval, release workflow and helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.time import utc_now
from app.models.p3 import LegalHold
from app.models.user import User
from app.services.audit_service import record_audit
from app.services.deletion_service import serialize_hold

VALID_TARGET_TYPES = {"email_message", "email_account", "user"}


def list_holds(db: Session, *, status: str | None = None, limit: int = 200) -> list[LegalHold]:
    stmt = select(LegalHold).order_by(LegalHold.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(LegalHold.status == status)
    return list(db.scalars(stmt).all())


def get_hold(db: Session, hold_id: str) -> LegalHold:
    hold = db.get(LegalHold, hold_id)
    if hold is None:
        raise NotFoundError("Legal hold not found.", code="legal_hold_not_found")
    return hold


def create_hold(db: Session, admin: User, payload: Any) -> LegalHold:
    target_type = str(payload.target_type).strip().lower()
    if target_type not in VALID_TARGET_TYPES:
        raise AppError(
            "invalid_hold_target",
            f"target_type must be one of {sorted(VALID_TARGET_TYPES)}.",
            status_code=400,
        )
    if not str(payload.reason or "").strip() or not str(payload.basis or "").strip():
        raise AppError(
            "hold_reason_required",
            "Both reason and legal basis are required for a legal hold.",
            status_code=400,
        )
    hold = LegalHold(
        target_type=target_type,
        target_id=str(payload.target_id).strip(),
        scope=dict(payload.scope or {}),
        reason=str(payload.reason).strip(),
        basis=str(payload.basis).strip(),
        status="pending_approval",
        requested_by_user_id=admin.id,
    )
    db.add(hold)
    db.flush()
    record_audit(
        db,
        "legal_hold.requested",
        actor=admin,
        resource_type="legal_hold",
        resource_id=hold.id,
        details={"target_type": hold.target_type, "target_id": hold.target_id},
    )
    db.commit()
    return hold


def decide_hold(db: Session, reviewer: User, hold_id: str, *, approve: bool, note: str = "") -> LegalHold:
    hold = get_hold(db, hold_id)
    if hold.status != "pending_approval":
        raise AppError("hold_not_pending", "Legal hold is not awaiting approval.", status_code=400)
    hold.status = "active" if approve else "rejected"
    hold.approved_by_user_id = reviewer.id if approve else None
    hold.approved_at = utc_now() if approve else None
    if note:
        hold.scope = {**(hold.scope or {}), "approval_note": note}
    record_audit(
        db,
        "legal_hold.decided",
        actor=reviewer,
        resource_type="legal_hold",
        resource_id=hold.id,
        details={"approve": approve, "status": hold.status},
    )
    db.commit()
    return hold


def request_release(db: Session, admin: User, hold_id: str, reason: str) -> LegalHold:
    hold = get_hold(db, hold_id)
    if hold.status != "active":
        raise AppError("hold_not_active", "Only active legal holds can request release.", status_code=400)
    if not reason.strip():
        raise AppError("release_reason_required", "Release reason is required.", status_code=400)
    hold.status = "release_pending"
    hold.release_requested_by_user_id = admin.id
    hold.release_reason = reason.strip()
    record_audit(
        db,
        "legal_hold.release_requested",
        actor=admin,
        resource_type="legal_hold",
        resource_id=hold.id,
        details={"reason": reason.strip()},
    )
    db.commit()
    return hold


def decide_release(db: Session, legal_officer: User, hold_id: str, *, approve: bool) -> LegalHold:
    hold = get_hold(db, hold_id)
    if hold.status != "release_pending":
        raise AppError("hold_not_release_pending", "Legal hold is not awaiting release approval.", status_code=400)
    hold.status = "released" if approve else "active"
    if approve:
        hold.release_approved_by_user_id = legal_officer.id
        hold.release_approved_at = utc_now()
    else:
        hold.release_approved_by_user_id = None
        hold.release_approved_at = None
    record_audit(
        db,
        "legal_hold.release_decided",
        actor=legal_officer,
        resource_type="legal_hold",
        resource_id=hold.id,
        details={"approve": approve, "status": hold.status},
    )
    db.commit()
    return hold


def serialize(hold: LegalHold) -> dict[str, Any]:
    return serialize_hold(hold)
