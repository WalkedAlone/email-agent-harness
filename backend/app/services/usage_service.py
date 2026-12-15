"""Usage summary and quota helpers."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utc_now
from app.models.usage import UsageLedger
from app.models.user import User


def month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now or utc_now()
    start = datetime(current.year, current.month, 1, tzinfo=UTC)
    if current.month == 12:
        end = datetime(current.year + 1, 1, 1, tzinfo=UTC)
    else:
        end = datetime(current.year, current.month + 1, 1, tzinfo=UTC)
    return start, end


def usage_summary(db: Session, user: User) -> dict:
    settings = get_settings()
    start, end = month_bounds()
    base = select(
        func.coalesce(func.sum(UsageLedger.input_tokens), 0),
        func.coalesce(func.sum(UsageLedger.output_tokens), 0),
        func.coalesce(func.sum(UsageLedger.cached_tokens), 0),
        func.coalesce(func.sum(UsageLedger.total_tokens), 0),
        func.count(UsageLedger.id),
        func.coalesce(func.sum(UsageLedger.cost_usd), 0.0),
    ).where(
        UsageLedger.user_id == user.id,
        UsageLedger.created_at >= start,
        UsageLedger.created_at < end,
    )
    row = db.execute(base).one()
    by_task_rows = db.execute(
        select(
            UsageLedger.task_type,
            func.coalesce(func.sum(UsageLedger.input_tokens), 0),
            func.coalesce(func.sum(UsageLedger.output_tokens), 0),
            func.coalesce(func.sum(UsageLedger.total_tokens), 0),
            func.count(UsageLedger.id),
        )
        .where(
            UsageLedger.user_id == user.id,
            UsageLedger.created_at >= start,
            UsageLedger.created_at < end,
        )
        .group_by(UsageLedger.task_type)
        .order_by(func.sum(UsageLedger.total_tokens).desc())
    ).all()
    by_model_rows = db.execute(
        select(
            UsageLedger.model,
            func.coalesce(func.sum(UsageLedger.total_tokens), 0),
            func.count(UsageLedger.id),
        )
        .where(
            UsageLedger.user_id == user.id,
            UsageLedger.created_at >= start,
            UsageLedger.created_at < end,
        )
        .group_by(UsageLedger.model)
    ).all()
    return {
        "month": start.strftime("%Y-%m"),
        "input_tokens": int(row[0] or 0),
        "output_tokens": int(row[1] or 0),
        "cached_tokens": int(row[2] or 0),
        "total_tokens": int(row[3] or 0),
        "calls": int(row[4] or 0),
        "cost_usd": float(row[5] or 0.0),
        "input_token_limit": settings.user_monthly_input_token_limit,
        "output_token_limit": settings.user_monthly_output_token_limit,
        "by_task": [
            {
                "task_type": task_type,
                "input_tokens": int(input_tokens or 0),
                "output_tokens": int(output_tokens or 0),
                "total_tokens": int(total_tokens or 0),
                "calls": int(calls or 0),
            }
            for task_type, input_tokens, output_tokens, total_tokens, calls in by_task_rows
        ],
        "by_model": [
            {"model": model, "total_tokens": int(total_tokens or 0), "calls": int(calls or 0)}
            for model, total_tokens, calls in by_model_rows
        ],
    }
