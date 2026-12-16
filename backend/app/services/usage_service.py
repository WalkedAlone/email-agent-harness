"""Usage summary and quota helpers."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utc_now
from app.models.usage import UsageLedger
from app.models.user import User


def _quota_level(used: int, limit: int) -> str:
    if limit <= 0:
        return "ok"
    ratio = used / limit
    if ratio >= 1.0:
        return "exceeded"
    if ratio >= 0.8:
        return "warning"
    return "ok"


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
            UsageLedger.model_source,
            UsageLedger.provider,
            func.coalesce(func.sum(UsageLedger.total_tokens), 0),
            func.coalesce(func.sum(UsageLedger.input_tokens), 0),
            func.coalesce(func.sum(UsageLedger.output_tokens), 0),
            func.count(UsageLedger.id),
        )
        .where(
            UsageLedger.user_id == user.id,
            UsageLedger.created_at >= start,
            UsageLedger.created_at < end,
        )
        .group_by(UsageLedger.model, UsageLedger.model_source, UsageLedger.provider)
    ).all()
    source_rows = db.execute(
        select(
            UsageLedger.model_source,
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
        .group_by(UsageLedger.model_source)
    ).all()
    ocr_pages = int(
        db.scalar(
            select(func.coalesce(func.sum(UsageLedger.ocr_pages), 0)).where(
                UsageLedger.user_id == user.id,
                UsageLedger.created_at >= start,
                UsageLedger.created_at < end,
            )
        )
        or 0
    )
    input_tokens = int(row[0] or 0)
    output_tokens = int(row[1] or 0)
    return {
        "month": start.strftime("%Y-%m"),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cached_tokens": int(row[2] or 0),
        "total_tokens": int(row[3] or 0),
        "calls": int(row[4] or 0),
        "cost_usd": float(row[5] or 0.0),
        "ocr_pages": ocr_pages,
        "input_token_limit": settings.user_monthly_input_token_limit,
        "output_token_limit": settings.user_monthly_output_token_limit,
        "input_quota_level": _quota_level(input_tokens, settings.user_monthly_input_token_limit),
        "output_quota_level": _quota_level(
            output_tokens, settings.user_monthly_output_token_limit
        ),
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
            {
                "model": model,
                "model_source": model_source,
                "provider": provider,
                "total_tokens": int(total_tokens or 0),
                "input_tokens": int(input_tokens or 0),
                "output_tokens": int(output_tokens or 0),
                "calls": int(calls or 0),
            }
            for model, model_source, provider, total_tokens, input_tokens, output_tokens, calls in by_model_rows
        ],
        "by_source": [
            {
                "model_source": source,
                "input_tokens": int(input_tokens or 0),
                "output_tokens": int(output_tokens or 0),
                "total_tokens": int(total_tokens or 0),
                "calls": int(calls or 0),
            }
            for source, input_tokens, output_tokens, total_tokens, calls in source_rows
        ],
    }


def usage_report(db: Session, user: User) -> dict:
    """Monthly usage report with daily series and quota warnings for the employee."""
    settings = get_settings()
    summary = usage_summary(db, user)
    start, end = month_bounds()
    rows = db.execute(
        select(
            func.date(UsageLedger.created_at),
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
        .group_by(func.date(UsageLedger.created_at))
        .order_by(func.date(UsageLedger.created_at))
    ).all()
    warnings: list[str] = []
    if summary["input_quota_level"] == "warning":
        warnings.append("Monthly input token usage reached 80% of the user quota.")
    if summary["input_quota_level"] == "exceeded":
        warnings.append("Monthly input token quota exceeded.")
    if summary["output_quota_level"] == "warning":
        warnings.append("Monthly output token usage reached 80% of the user quota.")
    if summary["output_quota_level"] == "exceeded":
        warnings.append("Monthly output token quota exceeded.")
    return {
        **summary,
        "daily": [
            {
                "day": str(day),
                "input_tokens": int(input_tokens or 0),
                "output_tokens": int(output_tokens or 0),
                "total_tokens": int(total_tokens or 0),
                "calls": int(calls or 0),
            }
            for day, input_tokens, output_tokens, total_tokens, calls in rows
        ],
        "warnings": warnings,
        "enterprise_input_token_limit": settings.enterprise_monthly_input_token_limit,
        "enterprise_output_token_limit": settings.enterprise_monthly_output_token_limit,
    }


def admin_usage_report(db: Session) -> dict:
    settings = get_settings()
    start, end = month_bounds()
    rows = db.execute(
        select(
            UsageLedger.user_id,
            func.coalesce(func.sum(UsageLedger.input_tokens), 0),
            func.coalesce(func.sum(UsageLedger.output_tokens), 0),
            func.coalesce(func.sum(UsageLedger.total_tokens), 0),
            func.coalesce(func.sum(UsageLedger.ocr_pages), 0),
            func.count(UsageLedger.id),
        )
        .where(
            UsageLedger.created_at >= start,
            UsageLedger.created_at < end,
            UsageLedger.model_source != "byok",
        )
        .group_by(UsageLedger.user_id)
    ).all()
    total_input = sum(int(row[1] or 0) for row in rows)
    total_output = sum(int(row[2] or 0) for row in rows)
    return {
        "month": start.strftime("%Y-%m"),
        "input_tokens": total_input,
        "output_tokens": total_output,
        "total_tokens": sum(int(row[3] or 0) for row in rows),
        "ocr_pages": sum(int(row[4] or 0) for row in rows),
        "calls": sum(int(row[5] or 0) for row in rows),
        "input_token_limit": settings.enterprise_monthly_input_token_limit,
        "output_token_limit": settings.enterprise_monthly_output_token_limit,
        "input_quota_level": _quota_level(total_input, settings.enterprise_monthly_input_token_limit),
        "output_quota_level": _quota_level(
            total_output, settings.enterprise_monthly_output_token_limit
        ),
        "by_user": [
            {
                "user_id": row[0],
                "input_tokens": int(row[1] or 0),
                "output_tokens": int(row[2] or 0),
                "total_tokens": int(row[3] or 0),
                "ocr_pages": int(row[4] or 0),
                "calls": int(row[5] or 0),
            }
            for row in rows
        ],
    }
