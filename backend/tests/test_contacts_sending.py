from __future__ import annotations

import base64
import hashlib
from datetime import timedelta
from email import policy
from email.parser import BytesParser

from app.connectors.email.base import OutgoingMessage, SendResult
from app.core.time import utc_now
from app.models.email import Attachment, EmailMessage, SyncCursor
from app.models.p2 import ExtractedTask
from app.models.user import User
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="p5alice@example.com", username="p5alice"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="P5 Alice",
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


def _bind_mock(client, headers, *, email="p5-demo@company.com"):
    created = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": email,
            "display_name": "Mock",
            "verify_connection": False,
            "is_default_send": True,
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def _search_message(client, headers, query: str):
    response = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": query, "scope": "all", "limit": 10},
    )
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert results, response.text
    return results[0]


def test_task_statuses_include_completed_and_filters(client, db_session):
    headers = _employee_headers(client, db_session, email="p5task@example.com", username="p5task")
    user = db_session.query(User).filter_by(email="p5task@example.com").one()
    task = ExtractedTask(
        user_id=user.id,
        title="提交季度报告",
        description="请于本周五前提交",
        due_at=utc_now() + timedelta(hours=2),
        status="candidate",
        source="model",
    )
    db_session.add(task)
    db_session.commit()

    candidate = client.get(
        "/api/v1/extractions", headers=headers, params={"status": "candidate"}
    )
    assert candidate.status_code == 200
    assert any(item["id"] == task.id for item in candidate.json()["tasks"])

    for status in ("confirmed", "completed", "dismissed", "candidate"):
        updated = client.patch(
            f"/api/v1/extractions/tasks/{task.id}",
            headers=headers,
            json={"status": status},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["status"] == status

    completed = client.patch(
        f"/api/v1/extractions/tasks/{task.id}",
        headers=headers,
        json={"status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    listed = client.get(
        "/api/v1/extractions", headers=headers, params={"status": "completed"}
    ).json()
    assert any(item["id"] == task.id for item in listed["tasks"])
    reminders = client.get(
        "/api/v1/extractions/reminders",
        headers=headers,
        params={"within_hours": 48},
    ).json()
    assert all(item["id"] != task.id for item in reminders["items"])

    invalid = client.patch(
        f"/api/v1/extractions/tasks/{task.id}",
        headers=headers,
        json={"status": "unknown"},
    )
    assert invalid.status_code == 422


def test_contacts_from_message_groups_and_crud(client, db_session):
    headers = _employee_headers(client, db_session, email="p5contact@example.com", username="p5contact")
    other_headers = _employee_headers(
        client, db_session, email="p5other@example.com", username="p5other"
    )
    account = _bind_mock(client, headers, email="p5-contact-demo@company.com")
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    message = _search_message(client, headers, "Quarterly review")

    group_a = client.post(
        "/api/v1/contact-groups",
        headers=headers,
        json={"name": "同事"},
    )
    assert group_a.status_code == 201, group_a.text
    group_a_id = group_a.json()["id"]
    group_b = client.post(
        "/api/v1/contact-groups",
        headers=headers,
        json={"name": "项目组", "description": "Kestrel 项目"},
    )
    assert group_b.status_code == 201
    group_b_id = group_b.json()["id"]

    saved = client.post(
        f"/api/v1/contacts/from-message/{message['message_id']}",
        headers=headers,
        json={"group_ids": [group_a_id]},
    )
    assert saved.status_code == 200, saved.text
    saved_body = saved.json()
    assert saved_body["created"] is True
    contact = saved_body["contact"]
    assert contact["email_address"] == message["from_address"].lower()
    assert contact["source"] == "received"
    assert [item["id"] for item in contact["groups"]] == [group_a_id]

    saved_again = client.post(
        f"/api/v1/contacts/from-message/{message['message_id']}",
        headers=headers,
    )
    assert saved_again.status_code == 200
    assert saved_again.json()["created"] is False
    assert saved_again.json()["contact"]["id"] == contact["id"]

    manual = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "email_address": "manual.contact@example.com",
            "display_name": "Manual Contact",
            "note": "手动添加",
            "group_ids": [group_b_id],
        },
    )
    assert manual.status_code == 201, manual.text
    manual_contact = manual.json()
    assert manual_contact["groups"][0]["name"] == "项目组"
    duplicate = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={"email_address": "manual.contact@example.com"},
    )
    assert duplicate.status_code == 409

    added = client.post(
        f"/api/v1/contact-groups/{group_a_id}/members",
        headers=headers,
        json={"contact_ids": [manual_contact["id"]]},
    )
    assert added.status_code == 200, added.text
    assert added.json()["member_count"] == 2

    in_group = client.get(
        "/api/v1/contacts", headers=headers, params={"group_id": group_a_id}
    )
    assert in_group.status_code == 200
    assert {item["email_address"] for item in in_group.json()} == {
        contact["email_address"],
        "manual.contact@example.com",
    }
    filtered = client.get(
        "/api/v1/contacts", headers=headers, params={"q": "manual.contact"}
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    renamed = client.patch(
        f"/api/v1/contact-groups/{group_a_id}",
        headers=headers,
        json={"name": "合作伙伴"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "合作伙伴"

    removed = client.delete(
        f"/api/v1/contact-groups/{group_a_id}/members/{manual_contact['id']}",
        headers=headers,
    )
    assert removed.status_code == 200
    after_remove = client.get(
        "/api/v1/contacts", headers=headers, params={"group_id": group_a_id}
    )
    assert len(after_remove.json()) == 1

    patched = client.patch(
        f"/api/v1/contacts/{contact['id']}",
        headers=headers,
        json={"display_name": "Executive Assistant", "note": "已备注"},
    )
    assert patched.status_code == 200
    assert patched.json()["display_name"] == "Executive Assistant"
    assert patched.json()["note"] == "已备注"

    assert (
        client.get(f"/api/v1/contacts/{contact['id']}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/contacts/{contact['id']}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/contact-groups/{group_a_id}",
            headers=other_headers,
            json={"name": "hacked"},
        ).status_code
        == 404
    )

    assert client.delete(f"/api/v1/contacts/{manual_contact['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/contact-groups/{group_b_id}", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/contact-groups/{group_a_id}", headers=headers).status_code == 200


class _RecordingConnector:
    def __init__(self) -> None:
        self.messages: list[OutgoingMessage] = []

    def capabilities(self):
        return {"send": True}

    def send(self, _context, message: OutgoingMessage) -> SendResult:
        self.messages.append(message)
        return SendResult(provider_message_id=f"recorded-{len(self.messages)}")


def test_draft_attachments_and_bulk_individual_send(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="p5send@example.com", username="p5send")
    _bind_mock(client, headers, email="p5-send-demo@company.com")

    created = client.post(
        "/api/v1/email/drafts",
        headers=headers,
        json={
            "mode": "new",
            "send_mode": "individual",
            "to": ["one@example.com", "two@example.com"],
            "subject": "群发通知",
            "body_text": "请查收附件。",
        },
    )
    assert created.status_code == 201, created.text
    draft = created.json()
    assert draft["send_mode"] == "individual"
    assert draft["attachments"] == []
    draft_id = draft["id"]

    text_bytes = b"hello attachment content"
    uploaded = client.post(
        f"/api/v1/email/drafts/{draft_id}/attachments",
        headers=headers,
        files={"file": ("report.txt", text_bytes, "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    attachment = uploaded.json()
    assert attachment["filename"] == "report.txt"
    assert attachment["mime_type"] == "text/plain"
    assert attachment["size_bytes"] == len(text_bytes)
    assert attachment["sha256"] == hashlib.sha256(text_bytes).hexdigest()

    zip_bytes = b"PK\x03\x04fake zip bytes"
    zipped = client.post(
        f"/api/v1/email/drafts/{draft_id}/attachments",
        headers=headers,
        files={"file": ("notes.zip", zip_bytes, "application/zip")},
    )
    assert zipped.status_code == 201, zipped.text

    removable = client.post(
        f"/api/v1/email/drafts/{draft_id}/attachments",
        headers=headers,
        files={"file": ("remove.txt", b"remove me", "text/plain")},
    )
    assert removable.status_code == 201
    removed = client.delete(
        f"/api/v1/email/drafts/{draft_id}/attachments/{removable.json()['id']}",
        headers=headers,
    )
    assert removed.status_code == 200

    blocked = client.post(
        f"/api/v1/email/drafts/{draft_id}/attachments",
        headers=headers,
        files={"file": ("malware.exe", b"MZ bad", "application/octet-stream")},
    )
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "attachment_type_blocked"

    download = client.get(
        f"/api/v1/email/drafts/{draft_id}/attachments/{attachment['id']}/download",
        headers=headers,
    )
    assert download.status_code == 200
    assert download.content == text_bytes

    fetched = client.get(f"/api/v1/email/drafts/{draft_id}", headers=headers)
    assert fetched.status_code == 200
    assert {item["filename"] for item in fetched.json()["attachments"]} == {
        "report.txt",
        "notes.zip",
    }

    connector = _RecordingConnector()
    monkeypatch.setattr(
        "app.services.email_draft_service.build_connector",
        lambda _account: connector,
    )

    preflight = client.get(f"/api/v1/email/drafts/{draft_id}/preflight", headers=headers)
    assert preflight.status_code == 200, preflight.text
    assert any("2 位收件人" in warning for warning in preflight.json()["warnings"])

    submitted = client.post(
        f"/api/v1/email/drafts/{draft_id}/submit",
        headers=headers,
        json={"confirm_warnings": True},
    )
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["draft"]["status"] == "sent"
    assert len(body["outbox_items"]) == 2
    assert {item["recipient_address"] for item in body["outbox_items"]} == {
        "one@example.com",
        "two@example.com",
    }
    assert all(item["status"] == "sent" for item in body["outbox_items"])
    assert len({item["provider_message_id"] for item in body["outbox_items"]}) == 2
    assert all(item["message_id"] and item["thread_id"] for item in body["outbox_items"])
    assert len({item["thread_id"] for item in body["outbox_items"]}) == 2
    assert len(connector.messages) == 2
    assert [message.to_addresses for message in connector.messages] == [
        ["one@example.com"],
        ["two@example.com"],
    ]
    for sent in connector.messages:
        assert [item.filename for item in sent.attachments] == ["report.txt", "notes.zip"]
        assert sent.attachments[0].content == text_bytes
    assert client.get(f"/api/v1/email/drafts/{draft_id}", headers=headers).status_code == 404

    outbox = client.get("/api/v1/email/outbox", headers=headers)
    assert outbox.status_code == 200
    sent_rows = [
        item
        for item in outbox.json()
        if item["recipient_address"] in {"one@example.com", "two@example.com"}
    ]
    assert {item["recipient_address"] for item in sent_rows} == {
        "one@example.com",
        "two@example.com",
    }
    assert all(item["message_id"] and item["thread_id"] for item in sent_rows)

    for sent_item in body["outbox_items"]:
        detail = client.get(
            f"/api/v1/email/threads/{sent_item['thread_id']}", headers=headers
        )
        assert detail.status_code == 200, detail.text
        sent_message = next(
            message
            for message in detail.json()["messages"]
            if message["id"] == sent_item["message_id"]
        )
        assert sent_message["subject"] == "群发通知"
        assert sent_message["body_text"] == "请查收附件。"
        assert sent_message["is_read"] is True
        assert sent_message["from_address"] == "p5-send-demo@company.com"
        attachments = {
            attachment["filename"]: attachment
            for attachment in sent_message["attachments"]
        }
        assert set(attachments) == {"report.txt", "notes.zip"}
        downloaded = client.get(
            f"/api/v1/email/attachments/{attachments['report.txt']['id']}/download",
            headers=headers,
        )
        assert downloaded.status_code == 200
        assert downloaded.content == text_bytes

    # Single mode sends one message to all recipients.
    single = client.post(
        "/api/v1/email/drafts",
        headers=headers,
        json={
            "mode": "new",
            "send_mode": "single",
            "to": ["alpha@example.com", "beta@example.com"],
            "subject": "单封群发",
            "body_text": "同一封邮件。",
        },
    )
    assert single.status_code == 201
    single_submitted = client.post(
        f"/api/v1/email/drafts/{single.json()['id']}/submit",
        headers=headers,
        json={"confirm_warnings": True},
    )
    assert single_submitted.status_code == 200, single_submitted.text
    assert len(single_submitted.json()["outbox_items"]) == 1
    assert connector.messages[-1].to_addresses == ["alpha@example.com", "beta@example.com"]


def test_mark_thread_read_persists_and_resync_preserves_read_state(client, db_session):
    headers = _employee_headers(client, db_session, email="p5read@example.com", username="p5read")
    account = _bind_mock(client, headers, email="p5-read-demo@company.com")
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    threads = client.get("/api/v1/email/threads", headers=headers).json()
    target = next(
        thread
        for thread in threads
        if thread["account_id"] == account["id"] and thread["unread_count"] > 0
    )
    detail_before = client.get(
        f"/api/v1/email/threads/{target['id']}", headers=headers
    )
    assert detail_before.status_code == 200
    unread_before = [
        message for message in detail_before.json()["messages"] if not message["is_read"]
    ]
    assert unread_before

    marked = client.post(
        f"/api/v1/email/threads/{target['id']}/read", headers=headers
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["thread_id"] == target["id"]
    assert marked.json()["marked_read"] == len(unread_before)
    assert marked.json()["unread_count"] == 0

    detail_after = client.get(
        f"/api/v1/email/threads/{target['id']}", headers=headers
    ).json()
    assert all(message["is_read"] for message in detail_after["messages"])
    refreshed = client.get("/api/v1/email/threads", headers=headers).json()
    target_after = next(thread for thread in refreshed if thread["id"] == target["id"])
    assert target_after["unread_count"] == 0
    assert target_after["latest_message"]["is_read"] is True

    # A full resync must not overwrite the locally saved read state.
    db_session.query(SyncCursor).filter(
        SyncCursor.account_id == account["id"]
    ).delete(synchronize_session=False)
    db_session.commit()
    resynced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert resynced.status_code == 200, resynced.text
    assert resynced.json()["messages_updated"] > 0
    detail_resynced = client.get(
        f"/api/v1/email/threads/{target['id']}", headers=headers
    ).json()
    assert all(message["is_read"] for message in detail_resynced["messages"])
    refreshed_again = client.get("/api/v1/email/threads", headers=headers).json()
    target_again = next(thread for thread in refreshed_again if thread["id"] == target["id"])
    assert target_again["unread_count"] == 0

    other_headers = _employee_headers(
        client, db_session, email="p5read-other@example.com", username="p5readother"
    )
    denied = client.post(
        f"/api/v1/email/threads/{target['id']}/read", headers=other_headers
    )
    assert denied.status_code == 404


def test_received_attachment_download_and_lazy_fetch(client, db_session, monkeypatch):
    from urllib.parse import quote

    headers = _employee_headers(
        client, db_session, email="p5download@example.com", username="p5download"
    )
    other_headers = _employee_headers(
        client, db_session, email="p5download-other@example.com", username="p5downloadother"
    )
    account = _bind_mock(client, headers, email="p5-download-demo@company.com")
    message = EmailMessage(
        account_id=account["id"],
        provider_message_id="download-message-1",
        from_address="sender@example.com",
        subject="附件下载测试",
        body_text="请查收附件。",
        sent_at=utc_now(),
    )
    db_session.add(message)
    db_session.flush()
    attachment = Attachment(
        message_id=message.id,
        account_id=account["id"],
        provider_attachment_id="att-download-1",
        filename="季度报告.txt",
        mime_type="text/plain",
        size_bytes=0,
        scan_status="clean",
        extraction_status="pending",
        content=None,
    )
    db_session.add(attachment)
    db_session.commit()

    unavailable = client.get(
        f"/api/v1/email/attachments/{attachment.id}/download", headers=headers
    )
    assert unavailable.status_code == 404
    assert unavailable.json()["error"]["code"] == "attachment_content_unavailable"

    lazy_content = "延迟拉取的附件内容".encode()

    def fake_refresh(db, user, attachment_id):
        target = db.get(Attachment, attachment_id)
        target.content = lazy_content
        target.size_bytes = len(lazy_content)
        db.commit()
        return target

    monkeypatch.setattr(
        "app.services.email_sync_service.refresh_attachment_content", fake_refresh
    )
    downloaded = client.get(
        f"/api/v1/email/attachments/{attachment.id}/download", headers=headers
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.content == lazy_content
    assert downloaded.headers["content-type"].startswith("text/plain")
    assert quote("季度报告.txt") in downloaded.headers["content-disposition"]
    assert downloaded.headers["x-content-type-options"] == "nosniff"

    forbidden = client.get(
        f"/api/v1/email/attachments/{attachment.id}/download", headers=other_headers
    )
    assert forbidden.status_code == 404


def test_gmail_send_mime_includes_attachments(monkeypatch):
    from app.connectors.email.base import AccountContext, AttachmentInfo
    from app.connectors.email.gmail import GmailConnector

    class FakeResponse:
        status_code = 200
        text = ""

        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    captured: dict = {}

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["json"] = kwargs["json"]
        return FakeResponse({"id": "gmail-attachment-1"})

    monkeypatch.setattr("app.connectors.email.gmail.httpx.request", fake_request)
    context = AccountContext(
        account_id="acc-gmail",
        email_address="me@gmail.com",
        credentials={"access_token": "token-1", "expires_at": 9999999999},
        config={},
        capabilities={"send": True},
    )
    result = GmailConnector().send(
        context,
        OutgoingMessage(
            to_addresses=["to@example.com"],
            subject="Attachment test",
            body_text="See attached.",
            attachments=[
                AttachmentInfo(
                    filename="report.txt",
                    mime_type="text/plain",
                    size_bytes=5,
                    content=b"hello",
                )
            ],
        ),
    )
    assert result.provider_message_id == "gmail-attachment-1"
    raw = captured["json"]["raw"]
    mime_bytes = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    parsed = BytesParser(policy=policy.default).parsebytes(mime_bytes)
    parts = [part for part in parsed.walk() if part.get_content_disposition() == "attachment"]
    assert len(parts) == 1
    assert parts[0].get_filename() == "report.txt"
    assert parts[0].get_content() == "hello"
