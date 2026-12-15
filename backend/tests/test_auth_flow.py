from __future__ import annotations

import pyotp

from app.core.exceptions import ConflictError
from app.models.user import User
from app.services.bootstrap_service import bootstrap_admin, is_bootstrap_completed

STRONG_PASSWORD = "StrongPass!2026"


def _bootstrap(db_session) -> tuple[User, str]:
    user, password = bootstrap_admin(db_session)
    return user, password


def test_bootstrap_admin_auth_flow_and_invites(client, db_session):
    admin, one_time_password = _bootstrap(db_session)
    assert admin.bootstrap_credential is True
    assert admin.must_change_password is True
    assert not admin.mfa_enabled
    assert not is_bootstrap_completed(db_session)

    # Login with one-time password enters forced password-change onboarding.
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin", "password": one_time_password},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["onboarding_required"] is True
    assert body["next_step"] == "change_password"
    onboarding_token = body["onboarding_token"]
    assert onboarding_token

    # Onboarding token cannot call protected APIs.
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {onboarding_token}"})
    assert me.status_code == 401

    # Change password, then receive the MFA setup onboarding token.
    changed = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {onboarding_token}"},
        json={"current_password": one_time_password, "new_password": STRONG_PASSWORD},
    )
    assert changed.status_code == 200
    changed_body = changed.json()
    assert changed_body["next_step"] == "mfa_setup"
    mfa_token = changed_body["onboarding_token"]

    setup = client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {mfa_token}"},
    )
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    code = pyotp.TOTP(secret).now()
    enabled = client.post(
        "/api/v1/auth/mfa/enable",
        headers={"Authorization": f"Bearer {mfa_token}"},
        json={"code": code},
    )
    assert enabled.status_code == 200
    tokens = enabled.json()
    assert tokens["authenticated"] is True
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["mfa_enabled"] is True

    # Subsequent login requires MFA challenge.
    login2 = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin", "password": STRONG_PASSWORD},
    )
    assert login2.status_code == 200
    body2 = login2.json()
    assert body2["mfa_required"] is True
    verify = client.post(
        "/api/v1/auth/mfa/verify",
        json={
            "challenge_token": body2["challenge_token"],
            "code": pyotp.TOTP(secret).now(),
        },
    )
    assert verify.status_code == 200
    assert verify.json()["authenticated"] is True

    # Admin can invite an employee.
    invite_resp = client.post(
        "/api/v1/admin/invites",
        headers=headers,
        json={"email": "alice@example.com", "role": "employee"},
    )
    assert invite_resp.status_code == 201
    invite_token = invite_resp.json()["token"]

    accepted = client.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite_token,
            "full_name": "Alice Zhang",
            "password": STRONG_PASSWORD,
            "locale": "zh-CN",
        },
    )
    assert accepted.status_code == 200
    employee_username = accepted.json()["username"]

    employee_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "alice@example.com", "password": STRONG_PASSWORD},
    )
    assert employee_login.status_code == 200
    emp_tokens = employee_login.json()
    assert emp_tokens["authenticated"] is True
    emp_headers = {"Authorization": f"Bearer {emp_tokens['access_token']}"}

    # Employee cannot access admin API.
    forbidden = client.get("/api/v1/admin/users", headers=emp_headers)
    assert forbidden.status_code == 403

    # Refresh rotates tokens.
    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != refresh_token

    # Admin can list users and audit logs.
    users = client.get("/api/v1/admin/users", headers=headers)
    assert users.status_code == 200
    assert {user["username"] for user in users.json()} >= {employee_username, "admin"}
    audit = client.get("/api/v1/admin/audit-logs", headers=headers)
    assert audit.status_code == 200
    assert any(item["action"] == "bootstrap.admin_created" for item in audit.json())

    # Second bootstrap is rejected.
    try:
        _bootstrap(db_session)
    except ConflictError:
        pass
    else:  # pragma: no cover
        raise AssertionError("second bootstrap should have been rejected")


def test_bootstrap_expired_credential_blocks_login(client, db_session):
    from datetime import timedelta

    from app.core.time import utc_now

    admin, password = _bootstrap(db_session)
    admin.bootstrap_password_expires_at = utc_now() - timedelta(hours=1)
    db_session.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin", "password": password},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "bootstrap_expired"


def test_health_endpoints(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["api"] == "/api/v1"
