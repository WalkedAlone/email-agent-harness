"""Connector construction and credential helpers."""

from __future__ import annotations

import json
from typing import Any

from app.connectors.email.base import (
    AccountContext,
    EmailConnector,
    UnsupportedCapabilityError,
)
from app.connectors.email.gmail import GmailConnector
from app.connectors.email.imap import ImapConnector
from app.connectors.email.mock import MockEmailConnector
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.email import EmailAccount


def encrypt_credentials(credentials: dict[str, Any]) -> str:
    return encrypt_secret(json.dumps(credentials, ensure_ascii=False))


def decrypt_credentials(account: EmailAccount) -> dict[str, Any]:
    if not account.credentials_encrypted:
        return {}
    try:
        return json.loads(decrypt_secret(account.credentials_encrypted))
    except Exception:
        return {}


def account_context(account: EmailAccount) -> AccountContext:
    return AccountContext(
        account_id=account.id,
        email_address=account.email_address,
        credentials=decrypt_credentials(account),
        config=dict(account.provider_config or {}),
        capabilities=dict(account.capabilities or {}),
    )


def build_connector(account: EmailAccount) -> EmailConnector:
    provider = (account.provider or "").lower()
    if provider == "mock":
        return MockEmailConnector()
    if provider == "imap":
        return ImapConnector(dict(account.provider_config or {}))
    if provider == "gmail":
        return GmailConnector()
    raise UnsupportedCapabilityError(f"Unsupported email provider: {account.provider!r}")
