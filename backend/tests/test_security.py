from __future__ import annotations

import pyotp
import pytest

from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.security import (
    create_jwt,
    decode_jwt,
    generate_one_time_password,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
    verify_totp,
)


def test_password_hash_roundtrip():
    hashed = hash_password("CorrectHorse!2026")
    assert hashed.startswith("scrypt$")
    assert verify_password("CorrectHorse!2026", hashed)
    assert not verify_password("WrongPassword!2026", hashed)


def test_password_strength_rules():
    validate_password_strength("StrongPass!2026", username="alice", email="alice@example.com")
    with pytest.raises(ValueError):
        validate_password_strength("short", username="alice")
    with pytest.raises(ValueError):
        validate_password_strength("alllowercaseletters", username="alice")
    with pytest.raises(ValueError):
        validate_password_strength("AliceStrongPass!2026", username="alice", email="alice@example.com")


def test_one_time_password_has_multiple_classes():
    password = generate_one_time_password(24)
    assert len(password) == 24
    assert any(ch.islower() for ch in password)
    assert any(ch.isupper() for ch in password)
    assert any(ch.isdigit() for ch in password)


def test_jwt_roundtrip_and_tamper_rejection():
    token = create_jwt("user-1", token_type="access", extra={"role": "employee"})
    payload = decode_jwt(token)
    assert payload["sub"] == "user-1"
    assert payload["type"] == "access"
    assert payload["role"] == "employee"
    with pytest.raises(ValueError):
        decode_jwt(token + "tampered")


def test_hash_token_is_deterministic():
    raw = "opaque-token-value"
    assert hash_token(raw) == hash_token(raw)
    assert hash_token(raw) != hash_token(raw + "x")


def test_encrypt_decrypt_secret():
    token = encrypt_secret("totp-secret")
    assert token != "totp-secret"
    assert decrypt_secret(token) == "totp-secret"


def test_totp_verification():
    secret = pyotp.random_base32()
    assert verify_totp(secret, pyotp.TOTP(secret).now())
    assert not verify_totp(secret, "000000")
