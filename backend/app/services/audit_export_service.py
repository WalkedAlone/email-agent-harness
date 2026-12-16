"""Audit log export for SIEM / compliance evidence."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog


def export_audit_logs(
    db: Session,
    *,
    fmt: str = "jsonl",
    action: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 5000,
) -> str:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    entries = list(db.scalars(stmt).all())
    rows: list[dict[str, Any]] = [
        {
            "id": entry.id,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
            "actor_user_id": entry.actor_user_id,
            "actor_email": entry.actor_email,
            "action": entry.action,
            "resource_type": entry.resource_type,
            "resource_id": entry.resource_id,
            "details": entry.details or {},
            "ip_address": entry.ip_address,
            "request_id": entry.request_id,
        }
        for entry in entries
    ]
    if fmt.lower() == "csv":
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=[
                "id",
                "created_at",
                "actor_user_id",
                "actor_email",
                "action",
                "resource_type",
                "resource_id",
                "ip_address",
                "request_id",
                "details",
            ],
        )
        writer.writeheader()
        for row in rows:
            csv_row = dict(row)
            csv_row["details"] = json.dumps(row["details"], ensure_ascii=False)
            writer.writerow(csv_row)
        return buffer.getvalue()
    return "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + ("\n" if rows else "")
