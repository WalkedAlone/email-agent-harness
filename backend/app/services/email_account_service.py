"""Email account lifecycle service: bind, update, delete, multi-mailbox limits."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.connectors.email.base import AccountContext, ConnectorError
from app.connectors.email.factory import decrypt_credentials, encrypt_credentials
from app.connectors.email.imap import ImapConnector
from app.connectors.email.mock import MockEmailConnector
from app.connectors.email.profiles import PROVIDER_META, resolve_imap_config
from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.time import utc_now
from app.models.email import EmailAccount
from app.models.user import User
from app.schemas.email import EmailAccountCreateRequest, EmailAccountUpdateRequest
from app.services.audit_service import record_audit


def sanitize_provider_config(config: dict[str, Any] | None) -> dict[str, Any]:
    if not config:
        return {}
    allowed = {
        "profile",
        "imap_host",
        "imap_port",
        "imap_ssl",
        "smtp_host",
        "smtp_port",
        "smtp_ssl",
        "auth_mode",
        "idle",
        "gmail_pubsub_topic",
        "gmail_watch_history_id",
        "gmail_watch_expiration",
    }
    return {key: value for key, value in config.items() if key in allowed}


def serialize_account(account: EmailAccount) -> dict[str, Any]:
    return {
        "id": account.id,
        "provider": account.provider,
        "account_type": account.account_type,
        "email_address": account.email_address,
        "display_name": account.display_name,
        "color": account.color,
        "auth_type": account.auth_type,
        "status": account.status,
        "capabilities": account.capabilities or {},
        "scopes": account.scopes or [],
        "sync_enabled": account.sync_enabled,
        "is_primary": account.is_primary,
        "is_default_send": account.is_default_send,
        "provider_config": sanitize_provider_config(account.provider_config),
        "last_sync_at": account.last_sync_at,
        "sync_error": account.sync_error,
        "created_at": account.created_at,
    }


def list_accounts(db: Session, user: User) -> list[EmailAccount]:
    return list(
        db.scalars(
            select(EmailAccount)
            .where(EmailAccount.user_id == user.id)
            .order_by(EmailAccount.created_at.asc())
        ).all()
    )


def get_owned_account(db: Session, user: User, account_id: str) -> EmailAccount:
    account = db.get(EmailAccount, account_id)
    if account is None or account.user_id != user.id:
        raise NotFoundError("Email account not found.", code="email_account_not_found")
    return account


def _apply_first_defaults(db: Session, user: User, account: EmailAccount) -> None:
    existing = int(
        db.scalar(
            select(func.count()).select_from(EmailAccount).where(EmailAccount.user_id == user.id)
        )
        or 0
    )
    if existing == 0:
        account.is_primary = True
        account.is_default_send = True


def create_account(
    db: Session,
    user: User,
    payload: EmailAccountCreateRequest,
    *,
    ip_address: str | None = None,
) -> EmailAccount:
    settings = get_settings()
    provider = payload.provider.strip().lower()
    if provider == "gmail":
        raise AppError(
            "gmail_oauth_required",
            "Gmail accounts must be bound with the OAuth flow.",
            status_code=400,
        )
    if provider not in {"mock", "imap"}:
        raise AppError("unsupported_provider", f"Unsupported provider: {provider!r}.", status_code=400)
    existing_accounts = list_accounts(db, user)
    if len(existing_accounts) >= settings.max_mailboxes_per_user:
        raise AppError(
            "mailbox_limit_reached",
            f"Each user can bind at most {settings.max_mailboxes_per_user} mailboxes.",
            status_code=400,
        )
    email_address = str(payload.email_address).strip().lower()
    duplicate = next(
        (
            item
            for item in existing_accounts
            if item.provider == provider and item.email_address.lower() == email_address
        ),
        None,
    )
    if duplicate is not None:
        raise ConflictError("This mailbox is already bound.", code="email_account_exists")

    account_type = payload.account_type if payload.account_type in {"personal", "shared", "delegated"} else "personal"
    if provider == "mock":
        meta = PROVIDER_META["mock"]
        account = EmailAccount(
            user_id=user.id,
            provider="mock",
            account_type=account_type,
            email_address=email_address,
            display_name=payload.display_name or "演示邮箱",
            color=payload.color or "#1f6feb",
            auth_type=str(meta["auth_type"]),
            credentials_encrypted=None,
            provider_config={},
            scopes=[],
            capabilities=dict(MockEmailConnector().capabilities()),
            status="connected",
        )
    else:
        overrides = {
            "imap_host": payload.imap_host,
            "imap_port": payload.imap_port,
            "imap_ssl": payload.imap_ssl,
            "smtp_host": payload.smtp_host,
            "smtp_port": payload.smtp_port,
            "smtp_ssl": payload.smtp_ssl,
        }
        try:
            config = resolve_imap_config(payload.provider_profile, overrides)
        except ValueError as exc:
            raise AppError("invalid_provider_profile", str(exc), status_code=400) from exc
        if not config.get("imap_host"):
            raise AppError(
                "imap_host_required",
                "IMAP host is required (choose a provider profile or provide imap_host).",
                status_code=400,
            )
        if not payload.password:
            raise AppError(
                "mailbox_credentials_required",
                "Mailbox authorization code or app password is required.",
                status_code=400,
            )
        username = payload.username or email_address
        credentials = {"username": username, "password": payload.password}
        connector = ImapConnector(config)
        if payload.verify_connection:
            context = AccountContext(
                account_id="new",
                email_address=email_address,
                credentials=credentials,
                config=config,
                capabilities=connector.capabilities(),
            )
            try:
                connector.test_connection(context)
            except ConnectorError as exc:
                raise AppError(
                    "mailbox_verification_failed",
                    f"Could not verify mailbox connection: {exc}",
                    status_code=400,
                ) from exc
        meta = PROVIDER_META["imap"]
        account = EmailAccount(
            user_id=user.id,
            provider="imap",
            account_type=account_type,
            email_address=email_address,
            display_name=payload.display_name or email_address,
            color=payload.color or "#0f4c81",
            auth_type=str(meta["auth_type"]),
            credentials_encrypted=encrypt_credentials(credentials),
            provider_config=config,
            scopes=[],
            capabilities=dict(connector.capabilities()),
            status="connected",
        )
    _apply_first_defaults(db, user, account)
    db.add(account)
    db.flush()
    record_audit(
        db,
        "email.account_bound",
        actor=user,
        resource_type="email_account",
        resource_id=account.id,
        details={"provider": account.provider, "email_address": account.email_address},
        ip_address=ip_address,
    )
    db.commit()
    return account


def _prepare_gmail_tokens(
    tokens: dict[str, Any], existing_credentials: dict[str, Any] | None = None
) -> dict[str, Any]:
    prepared = dict(tokens or {})
    if existing_credentials:
        for key in ("access_token", "refresh_token", "scope"):
            if not prepared.get(key) and existing_credentials.get(key):
                prepared[key] = existing_credentials[key]
    if prepared.get("access_token") and not prepared.get("expires_at"):
        try:
            expires_in = int(prepared.get("expires_in") or 3600)
        except (TypeError, ValueError):
            expires_in = 3600
        prepared["expires_at"] = int(utc_now().timestamp()) + max(60, expires_in)
    return prepared


def upsert_gmail_account(
    db: Session,
    user: User,
    *,
    email_address: str,
    tokens: dict[str, Any],
    scopes: list[str] | None = None,
    ip_address: str | None = None,
) -> EmailAccount:
    from app.connectors.email.gmail import GmailConnector

    settings = get_settings()
    accounts = list_accounts(db, user)
    normalized = email_address.strip().lower()
    existing = next(
        (item for item in accounts if item.provider == "gmail" and item.email_address == normalized),
        None,
    )
    if existing is not None:
        stored_tokens = _prepare_gmail_tokens(tokens, decrypt_credentials(existing))
        existing.credentials_encrypted = encrypt_credentials(stored_tokens)
        existing.scopes = scopes or existing.scopes or []
        existing.capabilities = dict(GmailConnector().capabilities())
        existing.status = "connected"
        existing.sync_error = None
        record_audit(
            db,
            "email.gmail_reauthorized",
            actor=user,
            resource_type="email_account",
            resource_id=existing.id,
            details={"email_address": existing.email_address},
            ip_address=ip_address,
        )
        db.commit()
        return existing
    if len(accounts) >= settings.max_mailboxes_per_user:
        raise AppError(
            "mailbox_limit_reached",
            f"Each user can bind at most {settings.max_mailboxes_per_user} mailboxes.",
            status_code=400,
        )

    stored_tokens = _prepare_gmail_tokens(tokens)
    account = EmailAccount(
        user_id=user.id,
        provider="gmail",
        account_type="personal",
        email_address=normalized,
        display_name=normalized,
        color="#d93025",
        auth_type="oauth2",
        credentials_encrypted=encrypt_credentials(stored_tokens),
        provider_config={},
        scopes=scopes or [],
        capabilities=dict(GmailConnector().capabilities()),
        status="connected",
    )
    _apply_first_defaults(db, user, account)
    db.add(account)
    db.flush()
    record_audit(
        db,
        "email.gmail_bound",
        actor=user,
        resource_type="email_account",
        resource_id=account.id,
        details={"email_address": account.email_address},
        ip_address=ip_address,
    )
    db.commit()
    return account


def configure_gmail_watch(db: Session, user: User, account_id: str) -> dict[str, str]:
    from app.connectors.email.factory import account_context, build_connector

    settings = get_settings()
    account = get_owned_account(db, user, account_id)
    if account.provider != "gmail":
        raise AppError(
            "gmail_only_feature",
            "Gmail Pub/Sub watch is only available for Gmail OAuth accounts.",
            status_code=400,
        )
    if not settings.gmail_pubsub_topic:
        raise AppError(
            "gmail_pubsub_not_configured",
            "Set HARNESS_GMAIL_PUBSUB_TOPIC before enabling Gmail push notifications.",
            status_code=400,
        )
    connector = build_connector(account)
    context = account_context(account)
    original_credentials = dict(context.credentials)
    try:
        watch = connector.watch(context, settings.gmail_pubsub_topic)  # type: ignore[attr-defined]
    finally:
        if context.credentials != original_credentials:
            account.credentials_encrypted = encrypt_credentials(context.credentials)
    config = dict(account.provider_config or {})
    config["gmail_pubsub_topic"] = settings.gmail_pubsub_topic
    config["gmail_watch_history_id"] = watch.get("history_id", "")
    config["gmail_watch_expiration"] = watch.get("expiration", "")
    account.provider_config = config
    record_audit(
        db,
        "email.gmail_watch_configured",
        actor=user,
        resource_type="email_account",
        resource_id=account.id,
        details={"topic": settings.gmail_pubsub_topic, "history_id": watch.get("history_id", "")},
    )
    db.commit()
    return {
        "account_id": account.id,
        "topic": settings.gmail_pubsub_topic,
        "history_id": watch.get("history_id", ""),
        "expiration": watch.get("expiration", ""),
    }


def update_account(
    db: Session,
    user: User,
    account_id: str,
    payload: EmailAccountUpdateRequest,
    *,
    ip_address: str | None = None,
) -> EmailAccount:
    account = get_owned_account(db, user, account_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("is_primary") is True:
        db.execute(
            update(EmailAccount)
            .where(EmailAccount.user_id == user.id, EmailAccount.id != account.id)
            .values(is_primary=False)
        )
    if changes.get("is_default_send") is True:
        db.execute(
            update(EmailAccount)
            .where(EmailAccount.user_id == user.id, EmailAccount.id != account.id)
            .values(is_default_send=False)
        )
    for key, value in changes.items():
        if value is not None:
            setattr(account, key, value)
    record_audit(
        db,
        "email.account_updated",
        actor=user,
        resource_type="email_account",
        resource_id=account.id,
        details={"changes": changes},
        ip_address=ip_address,
    )
    db.commit()
    return account


def delete_account(
    db: Session,
    user: User,
    account_id: str,
    *,
    ip_address: str | None = None,
) -> None:
    account = get_owned_account(db, user, account_id)
    was_primary = account.is_primary
    was_default_send = account.is_default_send
    email_address = account.email_address
    db.delete(account)
    db.flush()
    remaining = list_accounts(db, user)
    if remaining:
        if was_primary:
            remaining[0].is_primary = True
        if was_default_send:
            remaining[0].is_default_send = True
    record_audit(
        db,
        "email.account_unbound",
        actor=user,
        resource_type="email_account",
        resource_id=account_id,
        details={"email_address": email_address},
        ip_address=ip_address,
    )
    db.commit()
