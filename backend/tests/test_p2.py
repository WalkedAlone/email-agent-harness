from __future__ import annotations

import httpx

from app.core.pii import mask_text
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="p2alice@example.com", username="p2alice"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="P2 Alice",
        password="StrongPass!2026",
        role="employee",
    )
    db.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": "StrongPass!2026"},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _admin_headers(client, db):
    from app.services.auth_service import issue_tokens

    admin = create_user(
        db,
        email="p2admin@example.com",
        username="p2admin",
        full_name="P2 Admin",
        password="StrongPass!2026",
        role="admin",
    )
    admin.mfa_enabled = True
    db.commit()
    tokens = issue_tokens(db, admin, None)
    db.commit()
    return {"Authorization": f"Bearer {tokens.access_token}"}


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


def test_p2_draft_generation_confirmed_send_and_outbox(client, db_session):
    headers = _employee_headers(client, db_session)
    _bind_and_sync(client, headers)
    source = _find_message(client, headers, "contract renewal approval")
    draft_resp = client.post(
        "/api/v1/email/drafts",
        headers=headers,
        json={
            "mode": "reply",
            "source_message_id": source["message_id"],
            "generate_with_ai": True,
            "tone": "professional",
        },
    )
    assert draft_resp.status_code == 201, draft_resp.text
    draft = draft_resp.json()
    assert draft["generated_by_ai"] is True
    assert draft["subject"].lower().startswith("re:")
    assert draft["to_addresses"]
    assert draft["body_text"]
    draft_id = draft["id"]

    edited = client.patch(
        f"/api/v1/email/drafts/{draft_id}",
        headers=headers,
        json={"body_text": draft["body_text"] + "\n\nEdited by user."},
    )
    assert edited.status_code == 200
    assert "Edited by user." in edited.json()["body_text"]

    preflight = client.get(f"/api/v1/email/drafts/{draft_id}/preflight", headers=headers)
    assert preflight.status_code == 200
    assert isinstance(preflight.json()["warnings"], list)

    submitted = client.post(
        f"/api/v1/email/drafts/{draft_id}/submit",
        headers=headers,
        json={"confirm_warnings": True, "idempotency_key": "shared-send-key"},
    )
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["draft"]["status"] == "sent"
    assert body["outbox"]["status"] == "sent"
    assert body["outbox"]["provider_message_id"]
    assert body["outbox"]["draft_id"] is None
    outbox_id = body["outbox"]["id"]

    # Sent drafts are physically deleted; outbox history remains for audit.
    assert client.get(f"/api/v1/email/drafts/{draft_id}", headers=headers).status_code == 404
    duplicate = client.post(
        f"/api/v1/email/drafts/{draft_id}/submit",
        headers=headers,
        json={"confirm_warnings": True, "idempotency_key": "shared-send-key"},
    )
    assert duplicate.status_code == 404
    visible = client.get("/api/v1/email/drafts", headers=headers)
    assert visible.status_code == 200
    assert all(item["id"] != draft_id for item in visible.json())
    assert client.delete(f"/api/v1/email/drafts/{draft_id}", headers=headers).status_code == 404

    outbox = client.get("/api/v1/email/outbox", headers=headers)
    assert outbox.status_code == 200
    sent_item = next(item for item in outbox.json() if item["id"] == outbox_id)
    assert sent_item["status"] == "sent"
    assert sent_item["draft_id"] is None

    # An idempotency key belonging to another user cannot be reused or leaked.
    other_headers = _employee_headers(
        client, db_session, email="p2idem@example.com", username="p2idem"
    )
    other_account = _bind_and_sync(client, other_headers)
    other_draft = client.post(
        "/api/v1/email/drafts",
        headers=other_headers,
        json={
            "account_id": other_account["id"],
            "mode": "new",
            "to": ["client@example.com"],
            "subject": "Idempotency conflict",
            "body_text": "Body",
            "generate_with_ai": False,
        },
    )
    assert other_draft.status_code == 201, other_draft.text
    conflict = client.post(
        f"/api/v1/email/drafts/{other_draft.json()['id']}/submit",
        headers=other_headers,
        json={"confirm_warnings": True, "idempotency_key": "shared-send-key"},
    )
    assert conflict.status_code == 409

    # Outbox processing endpoint is idempotent for already sent items.
    processed = client.post("/api/v1/email/outbox/process", headers=headers)
    assert processed.status_code == 200
    assert processed.json()["processed"] >= 0


def test_p2_queued_draft_delete_blocked_and_failed_history_kept(
    client, db_session, monkeypatch
):
    from app.connectors.email.base import TransientError
    from app.services import email_draft_service as draft_service

    headers = _employee_headers(
        client, db_session, email="p2queue@example.com", username="p2queue"
    )
    account = _bind_and_sync(client, headers)
    created = client.post(
        "/api/v1/email/drafts",
        headers=headers,
        json={
            "account_id": account["id"],
            "mode": "new",
            "to": ["client@example.com"],
            "subject": "Queued draft",
            "body_text": "Will fail temporarily.",
            "generate_with_ai": False,
        },
    )
    assert created.status_code == 201, created.text
    draft_id = created.json()["id"]

    class FailingConnector:
        def capabilities(self):
            return {"send": True}

        def send(self, context, message):
            raise TransientError("temporary SMTP outage")

    monkeypatch.setattr(draft_service, "build_connector", lambda _account: FailingConnector())
    first = client.post(
        f"/api/v1/email/drafts/{draft_id}/submit",
        headers=headers,
        json={"confirm_warnings": True},
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["outbox"]["status"] == "queued"
    assert first_body["draft"]["status"] == "submitted"
    outbox_id = first_body["outbox"]["id"]

    blocked = client.delete(f"/api/v1/email/drafts/{draft_id}", headers=headers)
    assert blocked.status_code == 409

    retry1 = client.post(f"/api/v1/email/outbox/{outbox_id}/retry", headers=headers)
    assert retry1.status_code == 200, retry1.text
    assert retry1.json()["status"] == "queued"
    retry2 = client.post(f"/api/v1/email/outbox/{outbox_id}/retry", headers=headers)
    assert retry2.status_code == 200, retry2.text
    assert retry2.json()["status"] == "failed"

    deleted = client.delete(f"/api/v1/email/drafts/{draft_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert client.get(f"/api/v1/email/drafts/{draft_id}", headers=headers).status_code == 404
    outbox = client.get("/api/v1/email/outbox", headers=headers)
    item = next(item for item in outbox.json() if item["id"] == outbox_id)
    assert item["status"] == "failed"
    assert item["draft_id"] is None
    assert ("temporary SMTP outage" in (item["last_error"] or ""))
    assert client.post(f"/api/v1/email/outbox/{outbox_id}/retry", headers=headers).status_code == 400


def test_p2_draft_manual_delete_owned_only(client, db_session):
    headers = _employee_headers(
        client, db_session, email="p2draftdel@example.com", username="p2draftdel"
    )
    account = _bind_and_sync(client, headers)
    created = client.post(
        "/api/v1/email/drafts",
        headers=headers,
        json={
            "account_id": account["id"],
            "mode": "new",
            "to": ["client@example.com"],
            "subject": "Draft to delete",
            "body_text": "Temporary draft.",
            "generate_with_ai": False,
        },
    )
    assert created.status_code == 201, created.text
    draft_id = created.json()["id"]
    listed = client.get("/api/v1/email/drafts", headers=headers)
    assert any(item["id"] == draft_id for item in listed.json())

    other_headers = _employee_headers(
        client, db_session, email="p2other@example.com", username="p2other"
    )
    assert (
        client.delete(f"/api/v1/email/drafts/{draft_id}", headers=other_headers).status_code
        == 404
    )

    deleted = client.delete(f"/api/v1/email/drafts/{draft_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert client.get(f"/api/v1/email/drafts/{draft_id}", headers=headers).status_code == 404
    remaining = client.get("/api/v1/email/drafts", headers=headers)
    assert all(item["id"] != draft_id for item in remaining.json())


def test_p2_automation_rule_preview_approval_and_execution(client, db_session):
    headers = _employee_headers(client, db_session)
    _bind_and_sync(client, headers)
    message = _find_message(client, headers, "Invoice for hotel booking")

    created = client.post(
        "/api/v1/rules",
        headers=headers,
        json={
            "name": "Invoice labeling",
            "description": "Label invoice mails and create a draft",
            "conditions": {"subject_contains": "invoice", "has_attachments": True},
            "actions": [
                {"type": "add_label", "label": "Invoice"},
                {"type": "notify", "title_template": "发现发票邮件：{subject}"},
                {"type": "create_draft", "subject_template": "Re: {subject}", "body_template": "已收到发票，正在处理。"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    rule = created.json()
    assert rule["status"] == "pending"
    assert rule["enabled"] is False

    preview = client.post(
        f"/api/v1/rules/{rule['id']}/preview",
        headers=headers,
        json={"message_id": message["message_id"]},
    )
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    assert preview_body["matched"] is True
    assert preview_body["conditions_result"]["subject_contains"] is True
    assert len(preview_body["actions"]) == 3

    # Admin approves, then a fresh sync triggers the rule on new messages.
    admin_headers = _admin_headers(client, db_session)
    pending = client.get("/api/v1/admin/rules", headers=admin_headers, params={"status": "pending"})
    assert pending.status_code == 200
    assert any(item["id"] == rule["id"] for item in pending.json())
    decision = client.post(
        f"/api/v1/admin/rules/{rule['id']}/decision",
        headers=admin_headers,
        json={"approve": True},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "active"

    from app.models.email import EmailMessage
    from app.models.user import User
    from app.services.rule_service import evaluate_rules_for_message

    owner = db_session.query(User).filter_by(email="p2alice@example.com").one()
    message_row = db_session.query(EmailMessage).filter_by(id=message["message_id"]).one()
    runs = evaluate_rules_for_message(db_session, owner, message_row, trigger="manual")
    db_session.commit()
    assert runs and runs[0].matched is True
    assert runs[0].status == "applied"
    actions = [item["type"] for item in runs[0].actions]
    assert {"add_label", "notify", "create_draft"} <= set(actions)
    runs_resp = client.get(f"/api/v1/rules/{rule['id']}/runs", headers=headers)
    assert runs_resp.status_code == 200
    assert runs_resp.json()
    notifications = client.get("/api/v1/notifications", headers=headers)
    assert notifications.status_code == 200
    assert notifications.json()
    drafts = client.get("/api/v1/email/drafts", headers=headers)
    assert drafts.status_code == 200
    assert any(item["generated_by_ai"] is False for item in drafts.json())

    # Editing an approved rule resets it to pending approval again.
    updated = client.patch(
        f"/api/v1/rules/{rule['id']}",
        headers=headers,
        json={"description": "Updated description"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "pending"


def test_p2_attachment_extraction_scan_and_search(client, db_session):
    headers = _employee_headers(client, db_session)
    _bind_and_sync(client, headers)
    threads = client.get("/api/v1/email/threads", headers=headers)
    assert threads.status_code == 200
    attachment_id = None
    for thread in threads.json():
        detail = client.get(f"/api/v1/email/threads/{thread['id']}", headers=headers)
        assert detail.status_code == 200
        for message in detail.json()["messages"]:
            for attachment in message.get("attachments", []):
                if attachment["filename"] == "renewal-contract-notes.txt":
                    attachment_id = attachment["id"]
    assert attachment_id, "mock text attachment should exist"
    extracted = client.post(
        f"/api/v1/email/attachments/{attachment_id}/extract", headers=headers
    )
    assert extracted.status_code == 200, extracted.text
    body = extracted.json()
    assert body["scan_status"] == "clean"
    assert body["extraction_status"] == "extracted"
    assert "48,000" in (body["extracted_text"] or "")
    search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "48,000", "scope": "all", "limit": 10},
    )
    assert search.status_code == 200
    assert search.json()["results"]

    # A mismatched magic signature is rejected by the scan step.
    from app.models.email import Attachment, EmailMessage

    message = db_session.query(EmailMessage).filter_by(account_id=body_account_id(client, headers)).first()
    bad = Attachment(
        message_id=message.id,
        account_id=message.account_id,
        filename="fake.pdf",
        mime_type="application/pdf",
        size_bytes=7,
        content=b"not pdf",
    )
    db_session.add(bad)
    db_session.commit()
    rejected = client.post(f"/api/v1/email/attachments/{bad.id}/extract", headers=headers)
    assert rejected.status_code == 200
    assert rejected.json()["scan_status"] == "rejected"


def body_account_id(client, headers):
    accounts = client.get("/api/v1/email/accounts", headers=headers).json()
    return accounts[0]["id"]


def test_p2_ocr_extraction_with_mocked_ocr_service(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="p2ocr@example.com", username="p2ocr")
    _bind_and_sync(client, headers)
    from app.models.email import Attachment, EmailMessage

    account_id = body_account_id(client, headers)
    message = db_session.query(EmailMessage).filter_by(account_id=account_id).first()
    image = Attachment(
        message_id=message.id,
        account_id=account_id,
        filename="receipt.png",
        mime_type="image/png",
        size_bytes=8,
        content=b"\x89PNG\r\n\x1a\n",
        scan_status="pending",
        extraction_status="pending",
    )
    db_session.add(image)
    db_session.commit()

    real_settings = __import__("app.core.config", fromlist=["get_settings"]).get_settings()
    fake_settings = real_settings.model_copy(
        update={
            "ocr_enabled": True,
            "ocr_service_url": "http://ocr.local",
            "ocr_daily_page_limit": 100,
            "ocr_max_pages": 100,
        }
    )
    monkeypatch.setattr(
        "app.services.attachment_service.get_settings", lambda: fake_settings
    )

    class FakeOcrResponse:
        status_code = 200
        text = ""

        def json(self):
            return {"text": "OCR 发票金额 888 元", "pages": 1, "provider": "test-ocr"}

    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: FakeOcrResponse())
    extracted = client.post(
        f"/api/v1/email/attachments/{image.id}/extract", headers=headers
    )
    assert extracted.status_code == 200, extracted.text
    result = extracted.json()
    assert result["extraction_status"] == "extracted"
    assert "888" in result["extracted_text"]
    usage = client.get("/api/v1/usage/report", headers=headers)
    assert usage.status_code == 200
    assert usage.json()["ocr_pages"] >= 1


def test_p2_task_event_extraction_confirm_and_ical(client, db_session):
    headers = _employee_headers(client, db_session, email="finance-p2@example.com", username="financep2")
    account = _bind_and_sync(client, headers, email="finance-demo@company.com")
    message = _find_message(client, headers, "Quarterly review")
    extraction = client.post(
        f"/api/v1/email/messages/{message['message_id']}/extract", headers=headers
    )
    assert extraction.status_code == 200, extraction.text
    data = extraction.json()
    # A timed meeting invitation creates only an event, not an extra task.
    assert not data["tasks"], data
    assert data["events"], data
    event = data["events"][0]
    assert event["start_at"] is not None
    assert event["end_at"] is not None

    # A separate email with an explicit deadline creates a task candidate.
    messages = client.get(
        "/api/v1/email/messages",
        headers=headers,
        params={"account_ids": account["id"], "limit": 50},
    )
    assert messages.status_code == 200, messages.text
    task_message = next(
        item
        for item in messages.json()
        if "Contract renewal approval" in item["subject"]
        or "Parental leave policy" in item["subject"]
    )
    task_extraction = client.post(
        f"/api/v1/email/messages/{task_message['id']}/extract", headers=headers
    )
    assert task_extraction.status_code == 200, task_extraction.text
    task_data = task_extraction.json()
    assert task_data["tasks"], task_data
    assert not task_data["events"], task_data
    task = task_data["tasks"][0]
    # Relative times in the email body are resolved automatically.
    assert task["due_at"] is not None
    updated = client.patch(
        f"/api/v1/extractions/events/{event['id']}",
        headers=headers,
        json={
            "status": "confirmed",
            "start_at": "2026-12-17T10:00:00Z",
            "end_at": "2026-12-17T11:00:00Z",
            "location": "Oakland office",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "confirmed"
    ics = client.get("/api/v1/extractions/export.ics", headers=headers, params={"status": "confirmed"})
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text
    assert "BEGIN:VEVENT" in ics.text
    assert "Quarterly review" in ics.text

    # Users can delete their own extracted tasks and events; ownership is enforced.
    other_headers = _employee_headers(
        client, db_session, email="finance-other@example.com", username="financeother"
    )
    assert (
        client.delete(f"/api/v1/extractions/tasks/{task['id']}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/extractions/events/{event['id']}", headers=other_headers).status_code
        == 404
    )
    assert client.delete(f"/api/v1/extractions/tasks/{task['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/extractions/events/{event['id']}", headers=headers).status_code == 200
    remaining = client.get("/api/v1/extractions", headers=headers)
    assert remaining.status_code == 200
    assert all(item["id"] != task["id"] for item in remaining.json()["tasks"])
    assert all(item["id"] != event["id"] for item in remaining.json()["events"])
    assert client.delete(f"/api/v1/extractions/tasks/{task['id']}", headers=headers).status_code == 404
    assert client.delete(f"/api/v1/extractions/events/{event['id']}", headers=headers).status_code == 404

    # Soft delete: deleted items appear in recently deleted and can be restored.
    deleted_items = client.get("/api/v1/extractions/deleted", headers=headers)
    assert deleted_items.status_code == 200
    assert any(
        item["id"] == task["id"] and item["deleted_at"] for item in deleted_items.json()["tasks"]
    )
    assert any(
        item["id"] == event["id"] and item["deleted_at"]
        for item in deleted_items.json()["events"]
    )
    ics_after_delete = client.get(
        "/api/v1/extractions/export.ics", headers=headers, params={"status": "confirmed"}
    )
    assert ics_after_delete.status_code == 200
    assert "Quarterly review" not in ics_after_delete.text

    assert (
        client.post(
            f"/api/v1/extractions/tasks/{task['id']}/restore", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/extractions/events/{event['id']}/restore", headers=other_headers
        ).status_code
        == 404
    )
    restored_task = client.post(
        f"/api/v1/extractions/tasks/{task['id']}/restore", headers=headers
    )
    assert restored_task.status_code == 200, restored_task.text
    assert restored_task.json()["deleted_at"] is None
    restored_event = client.post(
        f"/api/v1/extractions/events/{event['id']}/restore", headers=headers
    )
    assert restored_event.status_code == 200, restored_event.text
    assert restored_event.json()["status"] == "confirmed"
    assert restored_event.json()["deleted_at"] is None
    remaining = client.get("/api/v1/extractions", headers=headers).json()
    assert any(item["id"] == task["id"] for item in remaining["tasks"])
    assert any(item["id"] == event["id"] for item in remaining["events"])
    deleted_items = client.get("/api/v1/extractions/deleted", headers=headers).json()
    assert all(item["id"] != task["id"] for item in deleted_items["tasks"])
    assert all(item["id"] != event["id"] for item in deleted_items["events"])
    ics_after_restore = client.get(
        "/api/v1/extractions/export.ics", headers=headers, params={"status": "confirmed"}
    )
    assert "Quarterly review" in ics_after_restore.text

    # Active items cannot be purged directly; deleted items can be purged permanently.
    assert (
        client.delete(f"/api/v1/extractions/events/{event['id']}/purge", headers=headers).status_code
        == 400
    )
    assert client.delete(f"/api/v1/extractions/tasks/{task['id']}", headers=headers).status_code == 200
    assert (
        client.delete(
            f"/api/v1/extractions/tasks/{task['id']}/purge", headers=other_headers
        ).status_code
        == 404
    )
    purged = client.delete(f"/api/v1/extractions/tasks/{task['id']}/purge", headers=headers)
    assert purged.status_code == 200, purged.text
    assert (
        client.delete(f"/api/v1/extractions/tasks/{task['id']}/purge", headers=headers).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/extractions/tasks/{task['id']}/restore", headers=headers
        ).status_code
        == 404
    )
    deleted_items = client.get("/api/v1/extractions/deleted", headers=headers).json()
    assert all(item["id"] != task["id"] for item in deleted_items["tasks"])


def test_p2_byok_policy_pii_and_usage_report(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="p2byok@example.com", username="p2byok")
    models = client.get("/api/v1/models", headers=headers)
    assert models.status_code == 200
    assert models.json()["models"]
    assert models.json()["providers"]

    credential = client.post(
        "/api/v1/me/model-credentials",
        headers=headers,
        json={
            "provider": "deepseek",
            "label": "My DeepSeek",
            "api_key": "sk-test-secret",
            "model_allowlist": ["deepseek-chat"],
        },
    )
    assert credential.status_code == 201, credential.text
    cred_body = credential.json()
    assert cred_body["api_key_masked"] == "******"
    assert "sk-test-secret" not in str(cred_body)
    credential_id = cred_body["id"]

    preference = client.patch(
        "/api/v1/me/model-preferences",
        headers=headers,
        json={
            "use_byok": True,
            "preferred_credential_id": credential_id,
            "preferred_model": "deepseek-chat",
        },
    )
    assert preference.status_code == 200, preference.text
    assert preference.json()["preference"]["use_byok"] is True

    # BYOK should call the personal key/base URL and record model_source=byok.
    _bind_and_sync(client, headers, email="finance-demo@company.com")
    captured: dict = {}

    class FakeResponse:
        status_code = 200
        text = ""

        def json(self):
            return {
                "model": "deepseek-chat",
                "choices": [{"message": {"content": "BYOK answer [msg]"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            }

    def fake_post(url, *, headers, json, timeout):
        captured.update({"url": url, "headers": headers})
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    ask = client.post(
        "/api/v1/email/ask",
        headers=headers,
        json={"question": "付款审批", "scope": "all"},
    )
    assert ask.status_code == 200, ask.text
    assert captured["url"].startswith("https://api.deepseek.com/v1/chat/completions")
    assert captured["headers"]["Authorization"] == "Bearer sk-test-secret"
    report = client.get("/api/v1/usage/report", headers=headers)
    assert report.status_code == 200
    assert any(item["model_source"] == "byok" for item in report.json()["by_source"])
    assert mask_text("联系 a@example.com 或 13800138000，身份证 110101199001011234") == (
        "联系 [EMAIL] 或 [PHONE]，身份证 [ID_CARD]"
    )

    # Admin policy can disable BYOK; the employee's next model call is blocked.
    admin_headers = _admin_headers(client, db_session)
    policy = client.patch(
        "/api/v1/admin/model-policy",
        headers=admin_headers,
        json={"byok_enabled": False},
    )
    assert policy.status_code == 200
    assert policy.json()["byok_enabled"] is False
    blocked = client.post(
        "/api/v1/email/ask",
        headers=headers,
        json={"question": "付款审批", "scope": "all"},
    )
    assert blocked.status_code == 403, blocked.text
    assert blocked.json()["error"]["code"] == "byok_disabled"
    admin_report = client.get("/api/v1/admin/usage-report", headers=admin_headers)
    assert admin_report.status_code == 200
    assert admin_report.json()["input_token_limit"] > 0


def test_p2_rule_action_validation_and_preview_results(client, db_session):
    headers = _employee_headers(client, db_session, email="p2rule@example.com", username="p2rule")
    bad = client.post(
        "/api/v1/rules",
        headers=headers,
        json={
            "name": "Danger",
            "conditions": {"subject_contains": "invoice"},
            "actions": [{"type": "forward", "to": "x@example.com"}],
        },
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "rule_action_not_allowed"
    rules = client.get("/api/v1/rules", headers=headers)
    assert rules.status_code == 200
    assert rules.json() == []

