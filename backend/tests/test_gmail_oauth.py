from __future__ import annotations

import base64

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
    # Override local .env OAuth credentials so this test is isolated from the
    # developer's live Gmail configuration.
    monkeypatch.setenv("HARNESS_GMAIL_CLIENT_ID", "")
    monkeypatch.setenv("HARNESS_GMAIL_CLIENT_SECRET", "")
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
    assert "gmail.send" in payload["auth_url"]
    assert payload["state"]

    monkeypatch.setattr(
        "app.api.v1.email.exchange_gmail_code",
        lambda code: {
            "access_token": "gmail-access",
            "refresh_token": "gmail-refresh",
            "scope": (
                "https://www.googleapis.com/auth/gmail.readonly "
                "https://www.googleapis.com/auth/gmail.send"
            ),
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
    assert set(account["scopes"]) >= {
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
    }

    invalid_state = client.post(
        "/api/v1/email/accounts/oauth/gmail/callback",
        headers=headers,
        json={"code": "auth-code", "state": "not-a-valid-token"},
    )
    assert invalid_state.status_code == 401


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def test_gmail_connector_refreshes_expired_token_and_sends(monkeypatch):
    from app.connectors.email.base import AccountContext, OutgoingMessage
    from app.connectors.email.gmail import GmailConnector
    from app.core.time import utc_now

    context = AccountContext(
        account_id="acc-1",
        email_address="me@gmail.com",
        credentials={
            "access_token": "old-access",
            "refresh_token": "refresh-1",
            "expires_at": 0,
        },
        config={"client_id": "cid", "client_secret": "secret"},
        capabilities={"send": True},
    )
    refresh_calls: list[dict] = []
    request_calls: list[tuple[str, str, dict]] = []

    def fake_post(url, data=None, timeout=None, **kwargs):
        refresh_calls.append(dict(data or {}))
        return _FakeResponse(200, {"access_token": "new-access", "expires_in": 3600})

    def fake_request(method, url, **kwargs):
        request_calls.append((method, url, kwargs))
        assert kwargs["headers"]["Authorization"] == "Bearer new-access"
        assert kwargs["json"]["raw"]
        return _FakeResponse(200, {"id": "gmail-msg-1"})

    monkeypatch.setattr("app.connectors.email.gmail.httpx.post", fake_post)
    monkeypatch.setattr("app.connectors.email.gmail.httpx.request", fake_request)

    result = GmailConnector().send(
        context,
        OutgoingMessage(
            to_addresses=["to@example.com"],
            subject="Test subject",
            body_text="Hello Gmail",
        ),
    )
    assert result.provider_message_id == "gmail-msg-1"
    assert refresh_calls and refresh_calls[0]["refresh_token"] == "refresh-1"
    assert context.credentials["access_token"] == "new-access"
    assert int(context.credentials["expires_at"]) > int(utc_now().timestamp())
    assert len(request_calls) == 1
    method, url, kwargs = request_calls[0]
    assert method == "POST"
    assert url.endswith("/messages/send")
    raw = kwargs["json"]["raw"]
    mime = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    assert b"Subject: Test subject" in mime
    assert b"Hello Gmail" in mime


def test_gmail_connector_retries_once_after_401_and_refreshes(monkeypatch):
    from app.connectors.email.base import AccountContext
    from app.connectors.email.gmail import GmailConnector

    context = AccountContext(
        account_id="acc-2",
        email_address="me@gmail.com",
        credentials={
            "access_token": "stale-access",
            "refresh_token": "refresh-2",
            "expires_at": 9999999999,
        },
        config={"client_id": "cid", "client_secret": "secret"},
        capabilities={},
    )
    auth_headers: list[str] = []
    refresh_count = 0

    def fake_post(url, data=None, timeout=None, **kwargs):
        nonlocal refresh_count
        refresh_count += 1
        return _FakeResponse(200, {"access_token": "fresh-access", "expires_in": 3600})

    def fake_request(method, url, **kwargs):
        auth_headers.append(kwargs["headers"]["Authorization"])
        if len(auth_headers) == 1:
            return _FakeResponse(401, {})
        return _FakeResponse(200, {"emailAddress": "me@gmail.com"})

    monkeypatch.setattr("app.connectors.email.gmail.httpx.post", fake_post)
    monkeypatch.setattr("app.connectors.email.gmail.httpx.request", fake_request)

    payload = GmailConnector()._get(context, "/profile")
    assert payload["emailAddress"] == "me@gmail.com"
    assert auth_headers == ["Bearer stale-access", "Bearer fresh-access"]
    assert refresh_count == 1
    assert context.credentials["access_token"] == "fresh-access"


def test_gmail_refreshed_credentials_persisted_and_sent_draft_removed(db_session, monkeypatch):
    from app.connectors.email.base import SendResult
    from app.connectors.email.factory import decrypt_credentials
    from app.models.email import EmailAccount
    from app.models.p2 import EmailDraft
    from app.schemas.p2 import DraftCreateRequest
    from app.services import email_account_service, email_draft_service

    user = create_user(
        db_session,
        email="gmailsend@example.com",
        username="gmailsend",
        full_name="Gmail Send",
        password="StrongPass!2026",
        role="employee",
    )
    db_session.commit()
    account = email_account_service.upsert_gmail_account(
        db_session,
        user,
        email_address="sender@gmail.com",
        tokens={
            "access_token": "old-access",
            "refresh_token": "refresh-1",
            "expires_in": 3600,
        },
        scopes=[
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
        ],
    )
    draft = email_draft_service.create_draft(
        db_session,
        user,
        DraftCreateRequest(
            account_id=account.id,
            mode="new",
            to=["client@example.com"],
            subject="Gmail send",
            body_text="Body",
            generate_with_ai=False,
        ),
    )

    class FakeConnector:
        def capabilities(self):
            return {"send": True}

        def send(self, context, message):
            context.credentials["access_token"] = "refreshed-token"
            context.credentials["expires_at"] = 9999999999
            return SendResult(provider_message_id="gm-sent-1")

    monkeypatch.setattr(email_draft_service, "build_connector", lambda _account: FakeConnector())
    result = email_draft_service.submit_draft(
        db_session, user, draft.id, confirm_warnings=True
    )
    assert result["draft"]["status"] == "sent"
    assert result["outbox"]["status"] == "sent"
    assert result["outbox"]["draft_id"] is None
    assert db_session.get(EmailDraft, draft.id) is None
    db_session.expire_all()
    stored = db_session.get(EmailAccount, account.id)
    credentials = decrypt_credentials(stored)
    assert credentials["access_token"] == "refreshed-token"
    assert credentials["refresh_token"] == "refresh-1"
