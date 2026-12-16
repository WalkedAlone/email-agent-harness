"""P2 administrator endpoints: model policy, rule approvals and usage report."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_admin_user
from app.db.session import get_db
from app.models.p2 import AutomationRule
from app.models.user import User
from app.schemas.p2 import (
    ModelPolicyUpdateRequest,
    RuleDecisionRequest,
    RuleResponse,
)
from app.services import model_credential_service, rule_service, usage_service

router = APIRouter(prefix="/admin", tags=["admin-p2"])


@router.get("/model-policy")
def get_model_policy(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return model_credential_service.get_model_policy(db)


@router.patch("/model-policy")
def update_model_policy(
    payload: ModelPolicyUpdateRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return model_credential_service.update_model_policy(
        db, admin, payload.model_dump(exclude_unset=True)
    )


@router.get("/rules", response_model=list[RuleResponse])
def list_all_rules(
    status: str | None = Query(default=None),
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> list[RuleResponse]:
    stmt = select(AutomationRule).order_by(AutomationRule.created_at.desc())
    if status:
        stmt = stmt.where(AutomationRule.status == status)
    rules = db.scalars(stmt).all()
    return [RuleResponse(**rule_service.serialize_rule(rule)) for rule in rules]


@router.post("/rules/{rule_id}/decision", response_model=RuleResponse)
def decide_rule(
    rule_id: str,
    payload: RuleDecisionRequest,
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> RuleResponse:
    rule = rule_service.decide_rule(db, admin, rule_id, approve=payload.approve)
    return RuleResponse(**rule_service.serialize_rule(rule))


@router.get("/usage-report")
def admin_usage_report(
    admin: User = Depends(get_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    return usage_service.admin_usage_report(db)
