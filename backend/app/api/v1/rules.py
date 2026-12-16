"""Automation rule and notification endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.p2 import (
    NotificationResponse,
    RuleCreateRequest,
    RulePreviewRequest,
    RulePreviewResponse,
    RuleResponse,
    RuleRunResponse,
    RuleUpdateRequest,
)
from app.services import rule_service

router = APIRouter(prefix="/rules", tags=["rules"])
notifications_router = APIRouter(prefix="/notifications", tags=["rules"])


@router.get("", response_model=list[RuleResponse])
def list_rules(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RuleResponse]:
    return [
        RuleResponse(**rule_service.serialize_rule(rule))
        for rule in rule_service.list_rules(db, user)
    ]


@router.post("", response_model=RuleResponse, status_code=201)
def create_rule(
    payload: RuleCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RuleResponse:
    rule = rule_service.create_rule(db, user, payload)
    return RuleResponse(**rule_service.serialize_rule(rule))


@router.patch("/{rule_id}", response_model=RuleResponse)
def update_rule(
    rule_id: str,
    payload: RuleUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RuleResponse:
    rule = rule_service.update_rule(db, user, rule_id, payload)
    return RuleResponse(**rule_service.serialize_rule(rule))


@router.delete("/{rule_id}", response_model=MessageResponse)
def delete_rule(
    rule_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    rule_service.delete_rule(db, user, rule_id)
    return MessageResponse(message="Rule deleted.")


@router.post("/{rule_id}/preview", response_model=RulePreviewResponse)
def preview_rule(
    rule_id: str,
    payload: RulePreviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RulePreviewResponse:
    return RulePreviewResponse(
        **rule_service.preview_rule(db, user, rule_id, payload.message_id)
    )


@router.get("/{rule_id}/runs", response_model=list[RuleRunResponse])
def list_rule_runs(
    rule_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RuleRunResponse]:
    return [
        RuleRunResponse(**rule_service.serialize_run(run))
        for run in rule_service.list_rule_runs(db, user, rule_id, limit=limit)
    ]


@notifications_router.get("", response_model=list[NotificationResponse])
def list_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    return [
        NotificationResponse(
            id=item.id,
            title=item.title,
            body=item.body,
            resource_type=item.resource_type,
            resource_id=item.resource_id,
            read_at=item.read_at,
            created_at=item.created_at,
        )
        for item in rule_service.list_notifications(db, user, limit=limit)
    ]


@notifications_router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    item = rule_service.mark_notification_read(db, user, notification_id)
    return NotificationResponse(
        id=item.id,
        title=item.title,
        body=item.body,
        resource_type=item.resource_type,
        resource_id=item.resource_id,
        read_at=item.read_at,
        created_at=item.created_at,
    )
