"""Usage summary endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.email import UsageResponse
from app.services import usage_service

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageResponse)
def get_usage(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UsageResponse:
    return UsageResponse(**usage_service.usage_summary(db, user))


@router.get("/report")
def get_usage_report(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return usage_service.usage_report(db, user)
