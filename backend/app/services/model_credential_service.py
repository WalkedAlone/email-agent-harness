"""Employee BYOK credentials, model preferences and enterprise model policy."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.exceptions import AppError, NotFoundError
from app.models.p2 import ModelCredential, UserModelSetting
from app.models.system import SystemSetting
from app.models.user import User
from app.services.audit_service import record_audit

POLICY_KEY = "model_policy"

PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "deepseek": {
        "display_name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
    },
    "openai": {
        "display_name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
    },
    "gemini": {
        "display_name": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.0-flash",
    },
    "anthropic": {
        "display_name": "Anthropic Claude",
        "base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-3-5-sonnet-latest",
    },
    "custom": {
        "display_name": "自定义 OpenAI 兼容网关",
        "base_url": "",
        "default_model": "",
    },
}


def default_model_policy() -> dict[str, Any]:
    settings = get_settings()
    return {
        "allow_external_models": settings.allow_external_models,
        "byok_enabled": settings.byok_enabled,
        "pii_masking_enabled": settings.pii_masking_enabled,
        "allow_attachment_full_text": settings.allow_attachment_full_text,
        "allowed_byok_providers": list(PROVIDER_PRESETS.keys()),
        "company_model": settings.default_model,
        "company_provider_mode": settings.model_provider_mode,
    }


def get_model_policy(db: Session) -> dict[str, Any]:
    policy = default_model_policy()
    row = db.get(SystemSetting, POLICY_KEY)
    if row and row.value:
        try:
            stored = json.loads(row.value)
            if isinstance(stored, dict):
                policy.update(stored)
        except json.JSONDecodeError:
            pass
    return policy


def update_model_policy(db: Session, admin: User, updates: dict[str, Any]) -> dict[str, Any]:
    policy = get_model_policy(db)
    allowed_keys = {
        "allow_external_models",
        "byok_enabled",
        "pii_masking_enabled",
        "allow_attachment_full_text",
        "allowed_byok_providers",
        "company_model",
    }
    for key, value in updates.items():
        if key in allowed_keys and value is not None:
            policy[key] = value
    row = db.get(SystemSetting, POLICY_KEY)
    if row is None:
        row = SystemSetting(key=POLICY_KEY, value="{}")
        db.add(row)
    row.value = json.dumps(policy, ensure_ascii=False)
    record_audit(
        db,
        "admin.model_policy_updated",
        actor=admin,
        resource_type="model_policy",
        resource_id=POLICY_KEY,
        details={key: updates[key] for key in updates if key in allowed_keys},
    )
    db.commit()
    return policy


def serialize_credential(credential: ModelCredential) -> dict[str, Any]:
    return {
        "id": credential.id,
        "provider": credential.provider,
        "provider_display_name": PROVIDER_PRESETS.get(credential.provider, {}).get(
            "display_name", credential.provider
        ),
        "label": credential.label,
        "base_url": credential.base_url,
        "api_key_masked": "******" if credential.encrypted_api_key else "",
        "model_allowlist": list(credential.model_allowlist or []),
        "enabled": credential.enabled,
        "created_at": credential.created_at,
        "updated_at": credential.updated_at,
    }


def list_credentials(db: Session, user: User) -> list[ModelCredential]:
    return list(
        db.scalars(
            select(ModelCredential)
            .where(ModelCredential.user_id == user.id)
            .order_by(ModelCredential.created_at.asc())
        ).all()
    )


def create_credential(
    db: Session,
    user: User,
    *,
    provider: str,
    api_key: str,
    label: str = "",
    base_url: str | None = None,
    model_allowlist: list[str] | None = None,
) -> ModelCredential:
    policy = get_model_policy(db)
    if not policy.get("byok_enabled"):
        raise AppError("byok_disabled", "Personal model keys are disabled by the administrator.", status_code=403)
    provider_key = provider.strip().lower()
    if provider_key not in PROVIDER_PRESETS:
        raise AppError("unsupported_model_provider", f"Unsupported provider: {provider}", status_code=400)
    allowed_providers = policy.get("allowed_byok_providers") or []
    if provider_key not in allowed_providers:
        raise AppError(
            "byok_provider_not_allowed",
            f"Provider {provider_key!r} is not enabled by the administrator.",
            status_code=403,
        )
    if not api_key.strip():
        raise AppError("api_key_required", "API key is required.", status_code=400)
    preset = PROVIDER_PRESETS[provider_key]
    resolved_base_url = (base_url or preset["base_url"]).strip().rstrip("/")
    if not resolved_base_url:
        raise AppError("base_url_required", "Base URL is required for a custom provider.", status_code=400)
    models = [item.strip() for item in (model_allowlist or []) if item and item.strip()]
    if not models and preset["default_model"]:
        models = [preset["default_model"]]
    credential = ModelCredential(
        user_id=user.id,
        provider=provider_key,
        label=label.strip() or preset["display_name"],
        base_url=resolved_base_url,
        encrypted_api_key=encrypt_secret(api_key.strip()),
        model_allowlist=models,
        enabled=True,
    )
    db.add(credential)
    db.flush()
    record_audit(
        db,
        "model.credential_created",
        actor=user,
        resource_type="model_credential",
        resource_id=credential.id,
        details={"provider": provider_key, "models": models},
    )
    db.commit()
    return credential


def get_credential_owned(db: Session, user: User, credential_id: str) -> ModelCredential:
    credential = db.get(ModelCredential, credential_id)
    if credential is None or credential.user_id != user.id:
        raise NotFoundError("Model credential not found.", code="model_credential_not_found")
    return credential


def delete_credential(db: Session, user: User, credential_id: str) -> None:
    credential = get_credential_owned(db, user, credential_id)
    setting = db.get(UserModelSetting, user.id)
    if setting and setting.preferred_credential_id == credential.id:
        setting.preferred_credential_id = None
        setting.use_byok = False
    db.delete(credential)
    record_audit(
        db,
        "model.credential_deleted",
        actor=user,
        resource_type="model_credential",
        resource_id=credential_id,
    )
    db.commit()


def get_setting(db: Session, user: User) -> UserModelSetting | None:
    return db.get(UserModelSetting, user.id)


def serialize_setting(setting: UserModelSetting | None) -> dict[str, Any]:
    if setting is None:
        return {
            "use_byok": False,
            "preferred_credential_id": None,
            "preferred_model": None,
        }
    return {
        "use_byok": setting.use_byok,
        "preferred_credential_id": setting.preferred_credential_id,
        "preferred_model": setting.preferred_model,
    }


def update_preference(
    db: Session,
    user: User,
    *,
    use_byok: bool | None = None,
    preferred_credential_id: str | None = None,
    preferred_model: str | None = None,
) -> UserModelSetting:
    setting = get_setting(db, user)
    if setting is None:
        setting = UserModelSetting(user_id=user.id, use_byok=False)
        db.add(setting)
    if preferred_credential_id is not None:
        credential = get_credential_owned(db, user, preferred_credential_id)
        if not credential.enabled:
            raise AppError("credential_disabled", "Selected model credential is disabled.", status_code=400)
        models = credential.model_allowlist or []
        if models and preferred_model and preferred_model not in models:
            raise AppError(
                "model_not_allowed",
                "Selected model is not in this credential's allowlist.",
                status_code=400,
            )
        setting.preferred_credential_id = credential.id
        if preferred_model is None and models:
            setting.preferred_model = models[0]
    if preferred_model is not None:
        setting.preferred_model = preferred_model.strip() or None
    if use_byok is not None:
        policy = get_model_policy(db)
        if use_byok:
            if not policy.get("byok_enabled"):
                raise AppError("byok_disabled", "Personal model keys are disabled.", status_code=403)
            if not setting.preferred_credential_id:
                raise AppError(
                    "model_credential_required",
                    "Add and select a model credential before enabling BYOK.",
                    status_code=400,
                )
        setting.use_byok = use_byok
    record_audit(
        db,
        "model.preference_updated",
        actor=user,
        resource_type="user_model_setting",
        resource_id=user.id,
        details=serialize_setting(setting),
    )
    db.commit()
    return setting


def decrypt_api_key(credential: ModelCredential) -> str:
    return decrypt_secret(credential.encrypted_api_key)


def available_models(db: Session, user: User) -> dict[str, Any]:
    settings = get_settings()
    policy = get_model_policy(db)
    credentials = list_credentials(db, user)
    models: list[dict[str, Any]] = [
        {
            "model": settings.default_model,
            "provider": settings.model_provider_mode,
            "source": "company",
            "label": f"公司默认模型 ({settings.default_model})",
        }
    ]
    for task_model in {
        settings.priority_model,
        settings.summary_model,
        settings.email_qa_model,
        settings.draft_model,
        settings.extraction_model,
    }:
        if task_model and all(item["model"] != task_model for item in models):
            models.append(
                {
                    "model": task_model,
                    "provider": settings.model_provider_mode,
                    "source": "company",
                    "label": f"公司模型 ({task_model})",
                }
            )
    for credential in credentials:
        if not credential.enabled:
            continue
        for model_name in credential.model_allowlist or []:
            models.append(
                {
                    "model": model_name,
                    "provider": credential.provider,
                    "source": "byok",
                    "credential_id": credential.id,
                    "label": f"个人 {credential.label} · {model_name}",
                }
            )
    return {
        "policy": policy,
        "providers": [
            {
                "provider": key,
                "display_name": value["display_name"],
                "default_base_url": value["base_url"],
                "default_model": value["default_model"],
                "enabled": bool(policy.get("byok_enabled")) and key in (policy.get("allowed_byok_providers") or []),
            }
            for key, value in PROVIDER_PRESETS.items()
        ],
        "models": models,
        "credentials": [serialize_credential(item) for item in credentials],
        "preference": serialize_setting(get_setting(db, user)),
    }
