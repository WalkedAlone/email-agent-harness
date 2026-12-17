from __future__ import annotations

from app.services.user_service import create_user


def _employee_headers(client, db, *, email="gmailer@example.com", username="gmailer"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Gmail User",
        password="StrongPass!2026",
        role="employee",
    )
    db.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": "StrongPass!2026"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _providers(client, headers):
    response = client.get("/api/v1/email/providers", headers=headers)
    assert response.status_code == 200, response.text
    return {item["provider"]: item for item in response.json()}


def test_gmail_oauth_start_callback_and_configuration(client, db_session, monkeypatch):
    from app.core.config import get_settings

    headers = _employee_headers(client, db_session)
    monkeypatch.delenv("HARNESS_GMAIL_CLIENT_ID", raising=False)
    monkeypatch.delenv("HARNESS_GMAIL_CLIENT_SECRET", raising=False)
    get_settings.cache_clear()

    assert _providers(client, headers)["gmail"]["configured"] is False
    not_configured = client.post("/api/v1/email/accounts/oauth/gmail/start", headers=headers)
    assert not_configured.status_code == 503

    monkeypatch.setenv("HARNESS_GMAIL_CLIENT_ID", "test-gmail-client")
    monkeypatch.setenv("HARNESS_GMAIL_CLIENT_SECRET", "test-gmail-secret")
    get_settings.cache_clear()

    assert _providers(client, headers)["gmail"]["configured"] is True
    started = client.post("/api/v1/email/accounts/oauth/gmail/start", headers=headers)
    assert started.status_code == 200, started.text
    payload = started.json()
    assert payload["auth_url"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client_id=test-gmail-client" in payload["auth_url"]
    assert "accounts%2Fgmail%2Fcallback" in payload["auth_url"]
    assert payload["state"]

    monkeypatch.setattr(
        "app.api.v1.email.exchange_gmail_code",
        lambda code: {
            "access_token": "gmail-access",
            "refresh_token": "gmail-refresh",
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
            "expires_in": 3600,
        },
    )
    monkeypatch.setattr(
        "app.api.v1.email.fetch_gmail_profile",
        lambda tokens: {"emailAddress": "Gmail.User@Example.com"},
    )
    callback = client.post(
        "/api/v1/email/accounts/oauth/gmail/callback",
        headers=headers,
        json={"code": "auth-code", "state": payload["state"]},
    )
    assert callback.status_code == 200, callback.text
    account = callback.json()
    assert account["provider"] == "gmail"
    assert account["email_address"] == "gmail.user@example.com"
    assert account["status"] == "connected"

    invalid_state = client.post(
        "/api/v1/email/accounts/oauth/gmail/callback",
        headers=headers,
        json={"code": "auth-code", "state": "not-a-valid-token"},
    )
    assert invalid_state.status_code == 401
