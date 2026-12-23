"""Recent search and AI Q&A history per user."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models.retrieval import SearchHistory
from app.models.user import User


def serialize_history(item: SearchHistory) -> dict[str, Any]:
    return {
        "id": item.id,
        "query": item.query,
        "kind": item.kind,
        "scope": item.scope,
        "account_ids": list(item.account_ids or []),
        "result_count": item.result_count or 0,
        "meta": item.meta or {},
        "created_at": item.created_at,
    }


def record_search(
    db: Session,
    user: User,
    *,
    query: str,
    kind: str = "search",
    scope: str = "primary",
    account_ids: list[str] | None = None,
    result_count: int = 0,
    meta: dict[str, Any] | None = None,
) -> SearchHistory | None:
    cleaned = " ".join((query or "").split())
    if not cleaned:
        return None
    existing = db.scalar(
        select(SearchHistory)
        .where(
            SearchHistory.user_id == user.id,
            SearchHistory.kind == kind,
            func.lower(SearchHistory.query) == cleaned.lower(),
        )
        .order_by(SearchHistory.created_at.desc())
        .limit(1)
    )
    if existing is None:
        existing = SearchHistory(
            user_id=user.id,
            query=cleaned[:2000],
            kind=kind,
            scope=scope,
            account_ids=list(account_ids or []),
            result_count=max(0, int(result_count)),
            meta=meta or {},
        )
        db.add(existing)
    else:
        existing.query = cleaned[:2000]
        existing.scope = scope
        existing.account_ids = list(account_ids or [])
        existing.result_count = max(0, int(result_count))
        existing.meta = meta or {}
        existing.created_at = utc_now()
    db.flush()
    return existing


def list_history(
    db: Session,
    user: User,
    *,
    limit: int = 8,
    kind: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(SearchHistory).where(SearchHistory.user_id == user.id)
    if kind:
        stmt = stmt.where(SearchHistory.kind == kind)
    rows = list(
        db.scalars(
            stmt.order_by(SearchHistory.created_at.desc()).limit(max(1, min(limit, 50)))
        ).all()
    )
    return [serialize_history(item) for item in rows]


def clear_history(db: Session, user: User) -> int:
    rows = list(
        db.scalars(
            select(SearchHistory).where(SearchHistory.user_id == user.id)
        ).all()
    )
    for row in rows:
        db.delete(row)
    db.flush()
    return len(rows)


def safe_account_ids(values: list[str] | None) -> list[str]:
    try:
        return json.loads(json.dumps(list(values or [])))
    except Exception:  # noqa: BLE001
        return []
