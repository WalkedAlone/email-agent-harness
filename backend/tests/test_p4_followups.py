from __future__ import annotations

import base64
import io
from datetime import timedelta

from app.core.time import utc_now
from app.llm.gateway import ModelUsage
from app.models.chat import ChatMessage
from app.models.email import Attachment, EmailMessage
from app.models.user import User
from app.services.model_service import ModelTaskResult
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="followup@example.com", username="followup"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Follow Up",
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


def _bind_mock(client, headers, *, email="demo3@company.com"):
    response = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": email,
            "display_name": "Mock",
            "verify_connection": False,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _blank_pdf_bytes() -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def test_sync_auto_extracts_attachments(client, db_session):
    headers = _employee_headers(client, db_session, email="autoatach@example.com", username="autoatach")
    account = _bind_mock(client, headers)
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text
    assert synced.json()["attachments_extracted"] >= 1

    threads = client.get("/api/v1/email/threads", headers=headers).json()
    found = None
    for thread in threads:
        detail = client.get(f"/api/v1/email/threads/{thread['id']}", headers=headers).json()
        for message in detail["messages"]:
            for attachment in message["attachments"]:
                if attachment["filename"] == "renewal-contract-notes.txt":
                    found = attachment
    assert found is not None
    assert found["extraction_status"] == "extracted"
    assert "48,000" in (found["extracted_text"] or "")

    search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "48,000", "scope": "all", "limit": 10},
    )
    assert search.status_code == 200
    assert search.json()["results"]


def test_scanned_pdf_attachment_uses_ocr_service(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="pdfocr@example.com", username="pdfocr")
    account = _bind_mock(client, headers)
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text

    message = db_session.query(EmailMessage).filter_by(account_id=account["id"]).first()
    assert message is not None
    pdf_bytes = _blank_pdf_bytes()
    attachment = Attachment(
        message_id=message.id,
        account_id=account["id"],
        filename="scanned-invoice.pdf",
        mime_type="application/pdf",
        size_bytes=len(pdf_bytes),
        content=pdf_bytes,
        scan_status="pending",
        extraction_status="pending",
    )
    db_session.add(attachment)
    db_session.commit()

    from app.core.config import get_settings

    fake_settings = get_settings().model_copy(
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

    calls: list[tuple[str, dict]] = []

    class FakeOcrResponse:
        status_code = 200
        text = ""

        def json(self):
            return {
                "text": "扫描版发票 金额 1234 元 发票号码 INV-001",
                "pages": 1,
                "provider": "tesseract",
                "model": "chi_sim+eng",
            }

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return FakeOcrResponse()

    monkeypatch.setattr("app.services.attachment_service.httpx.post", fake_post)
    extracted = client.post(
        f"/api/v1/email/attachments/{attachment.id}/extract", headers=headers
    )
    assert extracted.status_code == 200, extracted.text
    result = extracted.json()
    assert result["extraction_status"] == "extracted"
    assert "1234" in (result["extracted_text"] or "")
    assert len(calls) == 1
    url, kwargs = calls[0]
    assert url.endswith("/ocr")
    filename, content, mime = kwargs["files"]["file"]
    assert filename == "scanned-invoice.pdf"
    assert content == pdf_bytes
    assert mime == "application/pdf"
    assert kwargs["data"]["language"] == "ch"
    assert kwargs["data"]["max_pages"] == "100"
    usage = client.get("/api/v1/usage/report", headers=headers)
    assert usage.status_code == 200
    assert usage.json()["ocr_pages"] >= 1


def test_sync_auto_extracts_pending_pdf_with_ocr(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="autopdf@example.com", username="autopdf")
    account = _bind_mock(client, headers)
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text
    message = db_session.query(EmailMessage).filter_by(account_id=account["id"]).first()
    assert message is not None
    pdf_bytes = _blank_pdf_bytes()
    attachment = Attachment(
        message_id=message.id,
        account_id=account["id"],
        filename="auto-scanned-invoice.pdf",
        mime_type="application/pdf",
        size_bytes=len(pdf_bytes),
        content=pdf_bytes,
        scan_status="pending",
        extraction_status="pending",
    )
    db_session.add(attachment)
    db_session.commit()

    from app.core.config import get_settings

    fake_settings = get_settings().model_copy(
        update={
            "ocr_enabled": True,
            "ocr_service_url": "http://ocr.local",
            "ocr_daily_page_limit": 100,
            "ocr_max_pages": 100,
            "auto_extract_attachments": True,
            "auto_extract_max_attachments_per_sync": 20,
        }
    )
    monkeypatch.setattr(
        "app.services.attachment_service.get_settings", lambda: fake_settings
    )
    calls: list[str] = []

    class FakeOcrResponse:
        status_code = 200
        text = ""

        def json(self):
            return {"text": "自动 OCR 扫描发票 金额 777 元", "pages": 1, "provider": "tesseract"}

    def fake_post(url, **kwargs):
        calls.append(url)
        return FakeOcrResponse()

    monkeypatch.setattr("app.services.attachment_service.httpx.post", fake_post)
    resynced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert resynced.status_code == 200, resynced.text
    assert resynced.json()["attachments_extracted"] >= 1
    db_session.expire_all()
    refreshed = db_session.get(Attachment, attachment.id)
    assert refreshed is not None
    assert refreshed.extraction_status == "extracted"
    assert "777" in (refreshed.extracted_text or "")
    assert calls


def test_attachment_extract_refetches_missing_content(client, db_session):
    headers = _employee_headers(client, db_session, email="refetch@example.com", username="refetch")
    account = _bind_mock(client, headers)
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text
    attachment = (
        db_session.query(Attachment)
        .filter(Attachment.account_id == account["id"], Attachment.filename == "renewal-contract-notes.txt")
        .one()
    )
    attachment.content = None
    attachment.extracted_text = None
    attachment.scan_status = "pending"
    attachment.extraction_status = "pending"
    attachment.extraction_error = None
    db_session.commit()

    extracted = client.post(
        f"/api/v1/email/attachments/{attachment.id}/extract", headers=headers
    )
    assert extracted.status_code == 200, extracted.text
    result = extracted.json()
    assert result["extraction_status"] == "extracted"
    assert "48,000" in (result["extracted_text"] or "")
    db_session.expire_all()
    refreshed = db_session.get(Attachment, attachment.id)
    assert refreshed is not None and refreshed.content is not None


def test_gmail_sync_downloads_attachment_content(monkeypatch):
    from app.connectors.email.base import AccountContext
    from app.connectors.email.gmail import GmailConnector

    connector = GmailConnector()
    pdf_bytes = b"%PDF-1.4 fake scanned invoice"
    payload = {
        "id": "msg-1",
        "threadId": "thread-1",
        "labelIds": ["INBOX"],
        "snippet": "Invoice attached",
        "internalDate": str(int(utc_now().timestamp() * 1000)),
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "Subject", "value": "Invoice attached"},
                {"name": "From", "value": "Billing <billing@example.com>"},
                {"name": "To", "value": "me@example.com"},
            ],
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {"data": _b64url(b"Please see the attached invoice.")},
                },
                {
                    "mimeType": "application/pdf",
                    "filename": "invoice.pdf",
                    "body": {"attachmentId": "att-1", "size": len(pdf_bytes)},
                },
            ],
        },
    }
    calls: list[str] = []

    def fake_get(context, path, params=None):
        calls.append(path)
        if path == "/messages/msg-1":
            return payload
        if path == "/messages/msg-1/attachments/att-1":
            return {"data": _b64url(pdf_bytes), "size": len(pdf_bytes)}
        raise AssertionError(path)

    monkeypatch.setattr(connector, "_get", fake_get)
    raw = connector._fetch_raw_message(
        AccountContext(account_id="acc", email_address="me@gmail.com"), "msg-1"
    )
    assert calls == ["/messages/msg-1", "/messages/msg-1/attachments/att-1"]
    assert len(raw.attachments) == 1
    assert raw.attachments[0].filename == "invoice.pdf"
    assert raw.attachments[0].content == pdf_bytes


def test_invoice_triage_defaults_to_normal_unless_action_required(client, db_session, monkeypatch):
    from app.services.email_ai_service import _looks_like_routine_invoice

    assert _looks_like_routine_invoice(
        "Invoice for hotel booking", "Please find the attached invoice; payment is due Friday."
    )
    assert _looks_like_routine_invoice("电子发票已开具", "您的电子发票已开具，请查收。")
    assert not _looks_like_routine_invoice(
        "Urgent: supplier payment approval due today",
        "Please approve the invoice payment before 5pm today.",
    )

    headers = _employee_headers(client, db_session, email="invoice-triage@example.com", username="invoicetriage")
    account = _bind_mock(client, headers, email="demo3@company.com")
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text
    messages = client.get(
        "/api/v1/email/messages",
        headers=headers,
        params={"account_ids": account["id"], "limit": 50},
    ).json()
    invoice = next(item for item in messages if "Invoice for hotel booking" in item["subject"])

    def fake_urgent_run_task(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text="category: urgent\nreason: mentions a due date\nconfidence: 0.9",
            model="fake-priority",
            task_type=task,
            usage=ModelUsage(input_tokens=10, output_tokens=5),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_urgent_run_task)
    triaged = client.post(f"/api/v1/email/messages/{invoice['id']}/triage", headers=headers)
    assert triaged.status_code == 200, triaged.text
    assert triaged.json()["category"] == "normal"
    assert "发票" in triaged.json()["reason"]

    def fake_ignore_run_task(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text="category: ignore\nreason: automated invoice notice\nconfidence: 0.9",
            model="fake-priority",
            task_type=task,
            usage=ModelUsage(input_tokens=10, output_tokens=5),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_ignore_run_task)
    triaged_ignore = client.post(
        f"/api/v1/email/messages/{invoice['id']}/triage", headers=headers
    )
    assert triaged_ignore.status_code == 200, triaged_ignore.text
    assert triaged_ignore.json()["category"] == "normal"

    # A real payment approval request with today's deadline stays urgent.
    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_urgent_run_task)
    account2 = _bind_mock(client, headers, email="finance-demo@company.com")
    synced2 = client.post(f"/api/v1/email/accounts/{account2['id']}/sync", headers=headers, json={})
    assert synced2.status_code == 200, synced2.text
    messages2 = client.get(
        "/api/v1/email/messages",
        headers=headers,
        params={"account_ids": account2["id"], "limit": 50},
    ).json()
    urgent_payment = next(item for item in messages2 if "供应商付款审批" in item["subject"])
    triaged2 = client.post(
        f"/api/v1/email/messages/{urgent_payment['id']}/triage", headers=headers
    )
    assert triaged2.status_code == 200, triaged2.text
    assert triaged2.json()["category"] == "urgent"


def test_thread_summary_prompt_requires_simplified_chinese(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="zhsummary@example.com", username="zhsummary")
    account = _bind_mock(client, headers)
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text
    thread = client.get("/api/v1/email/threads", headers=headers).json()[0]

    captured: dict = {}

    def fake_summary_run_task(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="中文摘要：已总结关键结论与下一步行动。",
            model="fake-summary",
            task_type=task,
            usage=ModelUsage(input_tokens=20, output_tokens=10),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_summary_run_task)
    response = client.post(f"/api/v1/email/threads/{thread['id']}/summary", headers=headers)
    assert response.status_code == 200, response.text
    assert "简体中文" in captured["messages"][0]["content"]
    assert "中文摘要" in response.json()["summary"]


def test_chat_email_conversation_accepts_manual_extra_reference(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="manualref@example.com", username="manualref")
    account = _bind_mock(client, headers)
    synced = client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    assert synced.status_code == 200, synced.text
    threads = client.get("/api/v1/email/threads", headers=headers).json()
    thread = next(item for item in threads if (item["message_count"] or 0) >= 2)
    other_thread = next(item for item in threads if item["id"] != thread["id"])
    other_detail = client.get(
        f"/api/v1/email/threads/{other_thread['id']}", headers=headers
    ).json()
    other_message_id = other_detail["messages"][0]["id"]

    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "email", "thread_id": thread["id"]},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]

    captured: dict = {}

    def fake_chat_run_task(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text=f"已结合手动引用邮件回答 [{other_message_id}]",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=30, output_tokens=8),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_chat_run_task)
    response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={
            "content": "请对比我手动加入的这封邮件",
            "reference_message_ids": [other_message_id],
        },
    )
    assert response.status_code == 200, response.text
    system_prompt = captured["messages"][0]["content"]
    assert other_message_id in system_prompt
    referenced_ids = [item["message_id"] for item in response.json()["referenced_messages"]]
    assert other_message_id in referenced_ids
    assert len(referenced_ids) >= 2


def test_chat_uses_full_history_within_million_token_window(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="fullhistory@example.com", username="fullhistory")
    _bind_mock(client, headers)
    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]
    user = db_session.query(User).filter_by(email="fullhistory@example.com").one()
    base = utc_now()
    for index in range(24):
        db_session.add(
            ChatMessage(
                conversation_id=conversation_id,
                user_id=user.id,
                role="user" if index % 2 == 0 else "assistant",
                content=f"history turn {index}",
                created_at=base + timedelta(seconds=index),
            )
        )
    db_session.commit()

    captured: dict = {}

    def fake_chat_run_task(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="收到，已结合完整历史回答。",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=40, output_tokens=8),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_chat_run_task)
    response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "总结完整历史"},
    )
    assert response.status_code == 200, response.text
    history_messages = captured["messages"][1:-1]
    assert len(history_messages) == 24
    assert history_messages[0]["content"] == "history turn 0"
    assert history_messages[-1]["content"] == "history turn 23"
    usage = response.json()["context_usage"]
    assert usage["window_tokens"] == 1_000_000
    assert usage["history_messages_included"] == 24
    assert usage["history_truncated"] is False
    assert usage["estimated_input_tokens"] <= usage["input_budget_tokens"]


def test_chat_context_truncates_oldest_history_when_budget_is_small(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="smallwindow@example.com", username="smallwindow")
    _bind_mock(client, headers)
    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]
    user = db_session.query(User).filter_by(email="smallwindow@example.com").one()
    base = utc_now()
    for index in range(20):
        db_session.add(
            ChatMessage(
                conversation_id=conversation_id,
                user_id=user.id,
                role="user" if index % 2 == 0 else "assistant",
                content=f"history turn {index} " + "x" * 1800,
                created_at=base + timedelta(seconds=index),
            )
        )
    db_session.commit()

    from app.core.config import get_settings

    fake_settings = get_settings().model_copy(
        update={
            "chat_context_window_tokens": 4096,
            "chat_max_output_tokens": 512,
            "chat_email_excerpt_chars": 2000,
            "chat_attachment_excerpt_chars": 2000,
        }
    )
    monkeypatch.setattr("app.services.chat_service.get_settings", lambda: fake_settings)
    captured: dict = {}

    def fake_chat_run_task(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="已按预算截断历史后回答。",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=30, output_tokens=8),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_chat_run_task)
    response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "回答最新问题"},
    )
    assert response.status_code == 200, response.text
    usage = response.json()["context_usage"]
    assert usage["window_tokens"] == 4096
    assert usage["history_truncated"] is True
    assert 0 <= usage["history_messages_included"] < 20
    assert usage["estimated_input_tokens"] <= usage["input_budget_tokens"]
    assert captured["messages"][-1]["content"] == "Question: 回答最新问题"
