"""Background mailbox polling for new messages."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.email import EmailAccount
from app.models.user import User
from app.services import email_sync_service

logger = logging.getLogger(__name__)


def run_auto_sync_cycle() -> dict[str, int]:
    """Sync every eligible mailbox once and return aggregate counters."""

    settings = get_settings()
    counts = {
        "accounts_total": 0,
        "accounts_synced": 0,
        "accounts_failed": 0,
        "messages_created": 0,
        "attachments_extracted": 0,
        "auto_triaged": 0,
        "auto_summarized": 0,
        "tasks_created": 0,
        "events_created": 0,
        "notifications_created": 0,
    }
    if not settings.auto_sync_enabled:
        return counts
    db = get_session_factory()()
    try:
        accounts = list(
            db.scalars(
                select(EmailAccount).where(
                    EmailAccount.sync_enabled.is_(True),
                    EmailAccount.status.not_in(["needs_reauth", "disabled"]),
                )
            ).all()
        )
        counts["accounts_total"] = len(accounts)
        for account in accounts:
            user = db.get(User, account.user_id)
            if user is None or not user.is_active:
                continue
            try:
                result = email_sync_service.sync_account(db, user, account.id)
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                counts["accounts_failed"] += 1
                logger.warning(
                    "auto_sync_account_failed",
                    extra={
                        "account_id": account.id,
                        "error": str(exc)[:300],
                    },
                )
                continue
            counts["accounts_synced"] += 1
            counts["messages_created"] += int(result.get("messages_created") or 0)
            counts["attachments_extracted"] += int(result.get("attachments_extracted") or 0)
            counts["auto_triaged"] += int(result.get("auto_triaged") or 0)
            counts["auto_summarized"] += int(result.get("auto_summarized") or 0)
            counts["tasks_created"] += int(result.get("tasks_created") or 0)
            counts["events_created"] += int(result.get("events_created") or 0)
            counts["notifications_created"] += int(result.get("notifications_created") or 0)
        return counts
    finally:
        db.close()


def sync_account_in_background(account_id: str, user_id: str) -> None:
    """Run a single-account sync, used by Gmail Pub/Sub push notifications."""

    db = get_session_factory()()
    try:
        user = db.get(User, user_id)
        account = db.get(EmailAccount, account_id)
        if user is None or not user.is_active or account is None or not account.sync_enabled:
            return
        email_sync_service.sync_account(db, user, account.id)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning(
            "webhook_account_sync_failed",
            extra={"account_id": account_id, "error": str(exc)[:300]},
        )
    finally:
        db.close()


async def auto_sync_loop() -> None:
    """Long-running task started from the FastAPI lifespan."""

    settings = get_settings()
    await asyncio.sleep(max(1, settings.auto_sync_initial_delay_seconds))
    while True:
        try:
            summary: dict[str, Any] = await asyncio.to_thread(run_auto_sync_cycle)
            if summary.get("messages_created"):
                logger.info("auto_sync_cycle_completed", extra=summary)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            logger.exception("auto_sync_cycle_failed")
        await asyncio.sleep(max(10, settings.auto_sync_interval_seconds))
