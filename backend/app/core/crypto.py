"""Symmetric encryption for secrets at rest (TOTP secrets, later BYOK keys)."""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    if settings.master_key:
        raw = settings.master_key.encode("utf-8")
        try:
            # Accept a valid Fernet key directly.
            return Fernet(raw)
        except (ValueError, TypeError):
            key = base64.urlsafe_b64encode(hashlib.sha256(raw).digest())
            return Fernet(key)
    # Development fallback: derive a stable key from the application secret.
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Could not decrypt stored secret; master key may have changed") from exc
