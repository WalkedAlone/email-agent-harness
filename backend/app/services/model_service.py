"""Task-level model invocation and usage ledger recording."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.time import utc_now
from app.llm.gateway import ModelUsage, build_model_gateway
from app.models.usage import UsageLedger
from app.models.user import User

logger = logging.getLogger(__name__)


@dataclass
class ModelTaskResult:
    text: str
    model: str
    task_type: str
    usage: ModelUsage


def run_task(
    db: Session,
    *,
    task: str,
    messages: list[dict],
    user: User | None = None,
    account_id: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 2048,
) -> ModelTaskResult:
    started = time.perf_counter()
    try:
        gateway = build_model_gateway()
        model = gateway.model_for_task(task)
    except Exception as exc:  # noqa: BLE001
        raise AppError("model_unavailable", str(exc), status_code=503) from exc
    try:
        response = gateway.complete(
            task,
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            UsageLedger(
                user_id=user.id if user else None,
                account_id=account_id,
                model=model,
                task_type=task,
                latency_ms=elapsed_ms,
                status="error",
                error=str(exc)[:1000],
            )
        )
        db.commit()
        logger.warning("model_task_failed", extra={"task": task, "error": str(exc)[:300]})
        raise AppError("model_error", f"Model call failed: {exc}", status_code=502) from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    usage = response.usage
    db.add(
        UsageLedger(
            user_id=user.id if user else None,
            account_id=account_id,
            model=response.model,
            task_type=task,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cached_tokens=usage.cached_tokens,
            total_tokens=usage.input_tokens + usage.output_tokens,
            cost_usd=usage.cost_usd,
            latency_ms=elapsed_ms,
            status="success",
            created_at=utc_now(),
        )
    )
    return ModelTaskResult(
        text=response.text,
        model=response.model,
        task_type=task,
        usage=usage,
    )
