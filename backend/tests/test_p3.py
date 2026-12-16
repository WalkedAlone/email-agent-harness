from __future__ import annotations

import json

import pyotp

from app.services.user_service import create_user


def _user_headers(client, db, *, email, username, role="employee"):
    from app.services.auth_service import issue_tokens

    user = create_user(
        db,
        email=email,
        username=username,
        full_name=username,
        password="StrongPass!2026",
        role=role,
    )
    if role != "employee":
        user.mfa_enabled = True
    db.commit()
    if role == "employee":
        response = client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": "StrongPass!2026"},
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
    else:
        tokens = issue_tokens(db, user, None)
        db.commit()
        token = tokens.access_token
    return {"Authorization": f"Bearer {token}"}


def _bind_and_sync(client, headers, email="demo3@company.com"):
    created = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": email,
            "display_name": "Mock",
            "verify_connection": False,
        },
    )
    assert created.status_code == 201, created.text
    account = created.json()
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    return account


def _find_message(client, headers, query):
    response = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": query, "scope": "all", "limit": 10},
    )
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert results, response.text
    return results[0]


def test_p3_trash_restore_permanent_delete_cascade_and_tombstone(client, db_session):
    headers = _user_headers(client, db_session, email="p3alice@example.com", username="p3alice")
    _bind_and_sync(client, headers)
    message = _find_message(client, headers, "Invoice for hotel booking")
    message_id = message["message_id"]

    trashed = client.delete(f"/api/v1/email/messages/{message_id}", headers=headers)
    assert trashed.status_code == 200, trashed.text
    trash = client.get("/api/v1/trash", headers=headers)
    assert trash.status_code == 200
    assert any(item["id"] == message_id for item in trash.json())
    hidden = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "Invoice for hotel booking", "scope": "all", "limit": 10},
    )
    assert all(item["message_id"] != message_id for item in hidden.json()["results"])

    restored = client.post(f"/api/v1/trash/{message_id}/restore", headers=headers)
    assert restored.status_code == 200
    assert all(item["id"] != message_id for item in client.get("/api/v1/trash", headers=headers).json())
    visible = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "Invoice for hotel booking", "scope": "all", "limit": 10},
    )
    assert any(item["message_id"] == message_id for item in visible.json()["results"])

    # Permanent delete requires confirmation and removes attachments/derived rows.
    no_confirm = client.delete(f"/api/v1/email/messages/{message_id}", headers=headers)
    assert no_confirm.status_code == 200
    missing_confirm = client.delete(f"/api/v1/trash/{message_id}", headers=headers)
    assert missing_confirm.status_code == 400
    deleted = client.delete(
        f"/api/v1/trash/{message_id}", headers=headers, params={"confirm": "true"}
    )
    assert deleted.status_code == 200, deleted.text
    admin = _user_headers(client, db_session, email="p3admin@example.com", username="p3admin", role="admin")
    jobs = client.get("/api/v1/admin/deletion-jobs", headers=admin)
    assert jobs.status_code == 200
    assert any(job["target_id"] == message_id and job["status"] == "completed" for job in jobs.json())
    tombstones = client.get("/api/v1/admin/tombstones", headers=admin)
    assert tombstones.status_code == 200
    assert any(item["target_id"] == message_id for item in tombstones.json())

    # Simulate a backup restore resurrecting the message; tombstone replay removes it.
    from app.models.email import EmailMessage
    from app.services.deletion_service import apply_tombstones

    account_id = message["account_id"]
    db_session.add(
        EmailMessage(
            id=message_id,
            account_id=account_id,
            provider_message_id="restored-provider-id",
            subject="Resurrected message",
            body_text="should be removed",
        )
    )
    db_session.commit()
    result = apply_tombstones(db_session)
    assert result["removed"] >= 1
    assert db_session.get(EmailMessage, message_id) is None


def test_p3_legal_hold_workflow_blocks_and_allows_deletion(client, db_session):
    headers = _user_headers(client, db_session, email="p3bob@example.com", username="p3bob")
    _bind_and_sync(client, headers)
    message = _find_message(client, headers, "Contract renewal approval")
    message_id = message["message_id"]

    admin = _user_headers(client, db_session, email="p3admin2@example.com", username="p3admin2", role="admin")
    compliance = _user_headers(
        client,
        db_session,
        email="p3compliance@example.com",
        username="p3compliance",
        role="compliance_officer",
    )
    legal = _user_headers(
        client,
        db_session,
        email="p3legal@example.com",
        username="p3legal",
        role="legal_officer",
    )

    created = client.post(
        "/api/v1/admin/legal-holds",
        headers=admin,
        json={
            "target_type": "email_message",
            "target_id": message_id,
            "reason": "Potential dispute",
            "basis": "Litigation hold notice #2026-01",
            "scope": {"fields": ["body", "attachments"]},
        },
    )
    assert created.status_code == 201, created.text
    hold = created.json()
    assert hold["status"] == "pending_approval"

    # Only compliance officer can approve the hold.
    forbidden = client.post(
        f"/api/v1/admin/legal-holds/{hold['id']}/decision",
        headers=admin,
        json={"approve": True},
    )
    assert forbidden.status_code == 403
    approved = client.post(
        f"/api/v1/admin/legal-holds/{hold['id']}/decision",
        headers=compliance,
        json={"approve": True, "note": "Approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "active"

    client.delete(f"/api/v1/email/messages/{message_id}", headers=headers)
    blocked = client.delete(
        f"/api/v1/trash/{message_id}", headers=headers, params={"confirm": "true"}
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "legal_hold_active"
    assert any(item["id"] == message_id for item in client.get("/api/v1/trash", headers=headers).json())

    release_request = client.post(
        f"/api/v1/admin/legal-holds/{hold['id']}/release-request",
        headers=admin,
        json={"reason": "Matter closed"},
    )
    assert release_request.status_code == 200
    assert release_request.json()["status"] == "release_pending"
    wrong_role = client.post(
        f"/api/v1/admin/legal-holds/{hold['id']}/release-decision",
        headers=compliance,
        json={"approve": True},
    )
    assert wrong_role.status_code == 403
    released = client.post(
        f"/api/v1/admin/legal-holds/{hold['id']}/release-decision",
        headers=legal,
        json={"approve": True},
    )
    assert released.status_code == 200
    assert released.json()["status"] == "released"
    allowed = client.delete(
        f"/api/v1/trash/{message_id}", headers=headers, params={"confirm": "true"}
    )
    assert allowed.status_code == 200, allowed.text


def test_p3_retention_policy_and_cleanup(client, db_session):
    headers = _user_headers(client, db_session, email="p3carol@example.com", username="p3carol")
    _bind_and_sync(client, headers)
    message = _find_message(client, headers, "Invoice for hotel booking")
    client.delete(f"/api/v1/email/messages/{message['message_id']}", headers=headers)

    admin = _user_headers(client, db_session, email="p3admin3@example.com", username="p3admin3", role="admin")
    policy = client.patch(
        "/api/v1/admin/retention-policy",
        headers=admin,
        json={
            "trash_days": 0,
            "attachment_temp_days": 0,
            "email_cache_days": 0,
            "email_metadata_days": 1000,
            "audit_log_days": 1000,
        },
    )
    assert policy.status_code == 200, policy.text
    assert policy.json()["trash_days"] == 0

    dry_run = client.post(
        "/api/v1/admin/retention/run",
        headers=admin,
        json={"dry_run": True},
    )
    assert dry_run.status_code == 200
    dry = dry_run.json()
    assert dry["trash_deleted"] >= 1
    assert dry["attachment_content_expired"] >= 1
    assert dry["message_cache_cleared"] >= 1
    still_there = client.get("/api/v1/trash", headers=headers).json()
    assert any(item["id"] == message["message_id"] for item in still_there)

    real = client.post(
        "/api/v1/admin/retention/run",
        headers=admin,
        json={"dry_run": False},
    )
    assert real.status_code == 200
    result = real.json()
    assert result["trash_deleted"] >= 1
    assert client.get("/api/v1/trash", headers=headers).json() == []
    from app.models.email import Attachment, EmailMessage

    db_session.expire_all()
    remaining_message = (
        db_session.query(EmailMessage)
        .filter(EmailMessage.subject.like("%Contract renewal%"))
        .first()
    )
    assert remaining_message is not None
    assert remaining_message.body_text == ""
    attachment_rows = db_session.query(Attachment).all()
    assert attachment_rows
    assert all(item.content is None for item in attachment_rows)
    assert all(item.extracted_text is None for item in attachment_rows)


def test_p3_security_policy_mfa_and_audit_export(client, db_session):
    admin = _user_headers(client, db_session, email="p3admin4@example.com", username="p3admin4", role="admin")
    policy = client.patch(
        "/api/v1/admin/security-policy",
        headers=admin,
        json={
            "require_mfa_for_employees": True,
            "session_idle_minutes": 60,
            "admin_session_idle_minutes": 30,
            "max_session_hours": 12,
        },
    )
    assert policy.status_code == 200, policy.text
    assert policy.json()["require_mfa_for_employees"] is True

    create_user(
        db_session,
        email="p3mfa@example.com",
        username="p3mfa",
        full_name="MFA User",
        password="StrongPass!2026",
        role="employee",
    )
    db_session.commit()
    login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "p3mfa@example.com", "password": "StrongPass!2026"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["onboarding_required"] is True
    assert body["next_step"] == "mfa_setup"
    onboarding_token = body["onboarding_token"]
    setup = client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {onboarding_token}"},
    )
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    enabled = client.post(
        "/api/v1/auth/mfa/enable",
        headers={"Authorization": f"Bearer {onboarding_token}"},
        json={"code": pyotp.TOTP(secret).now()},
    )
    assert enabled.status_code == 200
    assert enabled.json()["authenticated"] is True

    audit_export = client.get(
        "/api/v1/admin/audit-logs/export",
        headers=admin,
        params={"fmt": "jsonl", "limit": 100},
    )
    assert audit_export.status_code == 200
    lines = [json.loads(line) for line in audit_export.text.splitlines() if line.strip()]
    assert any(item["action"] == "auth.login_success" for item in lines)
    assert any(item.get("request_id") for item in lines)
    csv_export = client.get(
        "/api/v1/admin/audit-logs/export",
        headers=admin,
        params={"fmt": "csv", "limit": 100},
    )
    assert csv_export.status_code == 200
    assert "created_at" in csv_export.text
    assert "auth.login_success" in csv_export.text


def test_p3_user_data_export_and_admin_batch_delete(client, db_session):
    headers = _user_headers(client, db_session, email="p3dave@example.com", username="p3dave")
    _bind_and_sync(client, headers)
    first = _find_message(client, headers, "Invoice for hotel booking")
    second = _find_message(client, headers, "Contract renewal approval")

    export = client.get("/api/v1/me/export", headers=headers)
    assert export.status_code == 200, export.text
    data = export.json()
    assert data["profile"]["email"] == "p3dave@example.com"
    assert data["accounts"]
    assert data["messages"]
    assert "credentials_encrypted" not in json.dumps(data)

    admin = _user_headers(client, db_session, email="p3admin5@example.com", username="p3admin5", role="admin")
    missing_confirm = client.post(
        "/api/v1/admin/deletions/batch",
        headers=admin,
        json={"message_ids": [first["message_id"], second["message_id"]], "confirm": False},
    )
    assert missing_confirm.status_code == 400
    batch = client.post(
        "/api/v1/admin/deletions/batch",
        headers=admin,
        json={
            "message_ids": [first["message_id"], second["message_id"], "missing-id"],
            "confirm": True,
            "reason": "test batch",
        },
    )
    assert batch.status_code == 200, batch.text
    result = batch.json()
    assert len(result["deleted"]) == 2
    assert len(result["failed"]) == 1
