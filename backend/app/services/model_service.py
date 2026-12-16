"""Task-level model invocation, BYOK routing, PII masking, quota and usage ledger."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.pii import mask_messages
from app.core.time import utc_now
from app.llm.gateway import (
    AnthropicCompatibleProvider,
    ModelGateway,
    ModelUsage,
    OpenAICompatibleProvider,
    build_model_gateway,
)
from app.models.p2 import UserModelSetting
from app.models.usage import UsageLedger
from app.models.user import User
from app.services import model_credential_service
from app.services.audit_service import record_audit
from app.services.usage_service import month_bounds

logger = logging.getLogger(__name__)


@dataclass
class ModelTaskResult:
    text: str
    model: str
    task_type: str
    usage: ModelUsage
    model_source: str = "company"
    provider: str = ""


@dataclass
class ResolvedGateway:
    gateway: ModelGateway
    provider: str
    source: str
    credential_id: str | None = None


def _company_usage_totals(db: Session, *, user_id: str | None = None) -> tuple[int, int]:
    start, end = month_bounds()
    stmt = select(
        func.coalesce(func.sum(UsageLedger.input_tokens), 0),
        func.coalesce(func.sum(UsageLedger.output_tokens), 0),
    ).where(
        UsageLedger.created_at >= start,
        UsageLedger.created_at < end,
        UsageLedger.model_source != "byok",
    )
    if user_id:
        stmt = stmt.where(UsageLedger.user_id == user_id)
    row = db.execute(stmt).one()
    return int(row[0] or 0), int(row[1] or 0)


def check_model_quota(db: Session, user: User | None) -> None:
    settings = get_settings()
    if user is not None:
        input_tokens, output_tokens = _company_usage_totals(db, user_id=user.id)
        if input_tokens >= settings.user_monthly_input_token_limit:
            raise AppError(
                "user_input_quota_exceeded",
                "Monthly input token quota reached for your account.",
                status_code=429,
            )
        if output_tokens >= settings.user_monthly_output_token_limit:
            raise AppError(
                "user_output_quota_exceeded",
                "Monthly output token quota reached for your account.",
                status_code=429,
            )
    enterprise_input, enterprise_output = _company_usage_totals(db)
    if enterprise_input >= settings.enterprise_monthly_input_token_limit:
        raise AppError(
            "enterprise_input_quota_exceeded",
            "Monthly enterprise input token quota reached.",
            status_code=429,
        )
    if enterprise_output >= settings.enterprise_monthly_output_token_limit:
        raise AppError(
            "enterprise_output_quota_exceeded",
            "Monthly enterprise output token quota reached.",
            status_code=429,
        )


def resolve_gateway(db: Session, user: User | None) -> ResolvedGateway:
    settings = get_settings()
    policy = model_credential_service.get_model_policy(db)
    setting: UserModelSetting | None = (
        model_credential_service.get_setting(db, user) if user is not None else None
    )
    if user is not None and setting is not None and setting.use_byok:
        if not policy.get("byok_enabled"):
            raise AppError("byok_disabled", "Personal model keys are disabled.", status_code=403)
        if not policy.get("allow_external_models"):
            raise AppError(
                "external_models_disabled",
                "External models are disabled by the administrator.",
                status_code=403,
            )
        if not setting.preferred_credential_id:
            raise AppError(
                "model_credential_required",
                "Select a personal model credential before using BYOK.",
                status_code=400,
            )
        credential = model_credential_service.get_credential_owned(
            db, user, setting.preferred_credential_id
        )
        if not credential.enabled:
            raise AppError(
                "credential_disabled", "Selected model credential is disabled.", status_code=400
            )
        allowed = policy.get("allowed_byok_providers") or []
        if credential.provider not in allowed:
            raise AppError(
                "byok_provider_not_allowed",
                f"Provider {credential.provider!r} is not enabled by the administrator.",
                status_code=403,
            )
        models = credential.model_allowlist or []
        model = setting.preferred_model or (models[0] if models else "")
        if not model:
            raise AppError(
                "model_required", "No model is configured on this credential.", status_code=400
            )
        if models and model not in models:
            raise AppError(
                "model_not_allowed",
                "Selected model is not allowed for this credential.",
                status_code=400,
            )
        api_key = model_credential_service.decrypt_api_key(credential)
        if credential.provider == "anthropic":
            provider = AnthropicCompatibleProvider(
                base_url=credential.base_url,
                api_key=api_key,
                timeout=settings.model_timeout_seconds,
            )
        else:
            provider = OpenAICompatibleProvider(
                base_url=credential.base_url,
                api_key=api_key,
                timeout=settings.model_timeout_seconds,
            )
        task_models = {
            task: model
            for task in ("priority", "summary", "email_qa", "draft", "extraction", "chat")
        }
        gateway = ModelGateway(
            default_model=model,
            provider=provider,
            task_models=task_models,
        )
        return ResolvedGateway(
            gateway=gateway,
            provider=credential.provider,
            source="byok",
            credential_id=credential.id,
        )
    mode = (settings.model_provider_mode or "mock").lower()
    if mode != "mock" and not policy.get("allow_external_models"):
        raise AppError(
            "external_models_disabled",
            "External models are disabled by the administrator.",
            status_code=403,
        )
    return ResolvedGateway(
        gateway=build_model_gateway(settings),
        provider=mode,
        source="company",
    )


def run_task(
    db: Session,
    *,
    task: str,
    messages: list[dict],
    user: User | None = None,
    account_id: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 2048,
    model: str | None = None,
) -> ModelTaskResult:
    started = time.perf_counter()
    policy = model_credential_service.get_model_policy(db)
    try:
        resolved = resolve_gateway(db, user)
        selected_model = model or resolved.gateway.model_for_task(task)
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AppError("model_unavailable", str(exc), status_code=503) from exc
    if resolved.source != "byok":
        check_model_quota(db, user)

    outbound_messages = messages
    if policy.get("pii_masking_enabled", True):
        outbound_messages, masked_hits = mask_messages(messages)
        if masked_hits:
            record_audit(
                db,
                "model.prompt_masked",
                actor=user,
                resource_type="model_task",
                details={"task": task, "masked_items": masked_hits},
            )

    try:
        response = resolved.gateway.complete(
            task,
            outbound_messages,
            model=selected_model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            UsageLedger(
                user_id=user.id if user else None,
                account_id=account_id,
                model=selected_model,
                provider=resolved.provider,
                model_source=resolved.source,
                credential_id=resolved.credential_id,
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
            provider=resolved.provider,
            model_source=resolved.source,
            credential_id=resolved.credential_id,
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
        model_source=resolved.source,
        provider=resolved.provider,
    )


def record_ocr_usage(
    db: Session,
    *,
    user: User | None,
    account_id: str | None,
    pages: int,
    model: str = "local-ocr",
    provider: str = "local",
    error: str | None = None,
) -> None:
    db.add(
        UsageLedger(
            user_id=user.id if user else None,
            account_id=account_id,
            model=model,
            provider=provider,
            model_source="local",
            task_type="ocr",
            ocr_pages=max(0, int(pages)),
            status="error" if error else "success",
            error=error[:1000] if error else None,
            created_at=utc_now(),
        )
    )
