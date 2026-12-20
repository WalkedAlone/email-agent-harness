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


def _role_headers(client, db, *, email, username, role):
    import pyotp

    from app.core.crypto import encrypt_secret

    privileged = role in {"admin", "compliance_officer", "legal_officer", "system_admin"}
    secret = pyotp.random_base32() if privileged else None
    create_user(
        db,
        email=email,
        username=username,
        full_name=f"Test {role}",
        password="StrongPass!2026",
        role=role,
        mfa_enabled=privileged,
        mfa_secret_encrypted=encrypt_secret(secret) if secret else None,
    )
    db.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": "StrongPass!2026"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    if data.get("mfa_required"):
        verified = client.post(
            "/api/v1/auth/mfa/verify",
            json={
                "challenge_token": data["challenge_token"],
                "code": pyotp.TOTP(secret).now(),
            },
        )
        assert verified.status_code == 200, verified.text
        data = verified.json()
    return {"Authorization": f"Bearer {data['access_token']}"}


def test_triage_feedback_calibration_team_scope_and_prompt_injection(
    client, db_session, monkeypatch
):
    headers = _employee_headers(
        client, db_session, email="feedback@example.com", username="feedback"
    )
    account = _bind_mock(client, headers)
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    messages = client.get(
        "/api/v1/email/messages",
        headers=headers,
        params={"account_ids": account["id"], "limit": 50},
    ).json()
    target = next(item for item in messages if "Kestrel" in item["subject"])

    def fake_normal_run_task(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text="category: normal\nreason: 模型判断为普通项目邮件\nconfidence: 0.7",
            model="fake-priority",
            task_type=task,
            usage=ModelUsage(input_tokens=10, output_tokens=5),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_normal_run_task)
    triaged = client.post(
        f"/api/v1/email/messages/{target['id']}/triage", headers=headers
    )
    assert triaged.status_code == 200, triaged.text
    assert triaged.json()["category"] == "normal"

    feedback = client.put(
        f"/api/v1/email/messages/{target['id']}/triage",
        headers=headers,
        json={
            "category": "urgent",
            "reason": "人工校准：董事会要求今日确认交付计划",
            "note": "紧急审批类邮件优先按 urgent 处理",
            "save_as_example": True,
            "scope": "user",
        },
    )
    assert feedback.status_code == 200, feedback.text
    result = feedback.json()
    assert result["category"] == "urgent"
    assert "董事会要求今日确认" in result["reason"]
    example = result["example"]
    assert example is not None
    assert example["scope"] == "user"
    assert example["model_category"] == "normal"
    assert example["category"] == "urgent"
    assert example["note"] == "紧急审批类邮件优先按 urgent 处理"

    listed = client.get("/api/v1/email/triage/examples", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [example["id"]]

    captured: dict = {}

    def fake_urgent_run_task(db, *, task, messages, **kwargs):
        captured["system_prompt"] = messages[0]["content"]
        return ModelTaskResult(
            text="category: urgent\nreason: 已参考人工校准样本\nconfidence: 0.9",
            model="fake-priority",
            task_type=task,
            usage=ModelUsage(input_tokens=20, output_tokens=5),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_urgent_run_task)
    retriaged = client.post(
        f"/api/v1/email/messages/{target['id']}/triage", headers=headers
    )
    assert retriaged.status_code == 200, retriaged.text
    prompt = captured["system_prompt"]
    assert "Calibration examples" in prompt
    assert "=> category: urgent" in prompt
    assert "人工校准：董事会要求今日确认交付计划" in prompt
    assert "紧急审批类邮件优先按 urgent 处理" in prompt

    forbidden = client.put(
        f"/api/v1/email/messages/{target['id']}/triage",
        headers=headers,
        json={
            "category": "normal",
            "reason": "无权限创建团队样本",
            "save_as_example": True,
            "scope": "team",
        },
    )
    assert forbidden.status_code == 403

    admin_headers = _role_headers(
        client,
        db_session,
        email="feedback-admin@example.com",
        username="feedbackadmin",
        role="admin",
    )
    admin_account = _bind_mock(client, admin_headers, email="feedback-admin-mock@company.com")
    admin_sync = client.post(
        f"/api/v1/email/accounts/{admin_account['id']}/sync", headers=admin_headers, json={}
    )
    assert admin_sync.status_code == 200, admin_sync.text
    admin_messages = client.get(
        "/api/v1/email/messages",
        headers=admin_headers,
        params={"account_ids": admin_account["id"], "limit": 50},
    ).json()
    admin_message = admin_messages[0]
    team_feedback = client.put(
        f"/api/v1/email/messages/{admin_message['id']}/triage",
        headers=admin_headers,
        json={
            "category": "ignore",
            "reason": "团队校准：营销通讯默认忽略",
            "note": "团队级规则",
            "save_as_example": True,
            "scope": "team",
        },
    )
    assert team_feedback.status_code == 200, team_feedback.text
    team_example = team_feedback.json()["example"]
    assert team_example["scope"] == "team"

    employee_examples = client.get(
        "/api/v1/email/triage/examples", headers=headers
    ).json()
    assert {item["id"] for item in employee_examples} == {
        example["id"],
        team_example["id"],
    }

    employee_delete = client.delete(
        f"/api/v1/email/triage/examples/{team_example['id']}", headers=headers
    )
    assert employee_delete.status_code == 404
    admin_delete = client.delete(
        f"/api/v1/email/triage/examples/{team_example['id']}", headers=admin_headers
    )
    assert admin_delete.status_code == 200
    remaining = client.get("/api/v1/email/triage/examples", headers=headers).json()
    assert [item["id"] for item in remaining] == [example["id"]]


def test_reminders_include_confirmed_tasks_events_and_google_calendar_link(
    client, db_session
):
    from urllib.parse import parse_qs, urlparse

    from app.models.p2 import ExtractedEvent, ExtractedTask

    headers = _employee_headers(
        client, db_session, email="reminders@example.com", username="reminders"
    )
    user = db_session.query(User).filter_by(email="reminders@example.com").one()
    now = utc_now()
    overdue_task = ExtractedTask(
        user_id=user.id,
        title="已逾期任务",
        description="需要立即处理",
        due_at=now - timedelta(hours=3),
        status="confirmed",
        source="model",
    )
    due_soon_task = ExtractedTask(
        user_id=user.id,
        title="今天到期的任务",
        description="两小时内完成",
        due_at=now + timedelta(hours=2),
        status="confirmed",
        source="model",
    )
    candidate_task = ExtractedTask(
        user_id=user.id,
        title="未确认候选任务",
        due_at=now + timedelta(hours=1),
        status="candidate",
        source="model",
    )
    outside_task = ExtractedTask(
        user_id=user.id,
        title="超出提醒窗口任务",
        due_at=now + timedelta(hours=72),
        status="confirmed",
        source="model",
    )
    meeting = ExtractedEvent(
        user_id=user.id,
        title="项目评审会议",
        description="评审交付计划",
        start_at=now + timedelta(hours=5),
        end_at=now + timedelta(hours=6),
        location="上海办公室",
        meeting_url="https://meet.example.com/room-1",
        status="confirmed",
        source="model",
    )
    other_user = create_user(
        db_session,
        email="other-reminders@example.com",
        username="otherreminders",
        full_name="Other",
        password="StrongPass!2026",
        role="employee",
    )
    db_session.commit()
    other_task = ExtractedTask(
        user_id=other_user.id,
        title="其他用户任务",
        due_at=now + timedelta(hours=1),
        status="confirmed",
        source="model",
    )
    db_session.add_all(
        [overdue_task, due_soon_task, candidate_task, outside_task, meeting, other_task]
    )
    db_session.commit()

    response = client.get(
        "/api/v1/extractions/reminders",
        headers=headers,
        params={"within_hours": 48},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["within_hours"] == 48
    assert data["overdue"] == 1
    assert data["due_soon"] == 2
    ids = [item["id"] for item in data["items"]]
    assert candidate_task.id not in ids
    assert outside_task.id not in ids
    assert other_task.id not in ids
    assert ids == [overdue_task.id, due_soon_task.id, meeting.id]
    overdue_item = data["items"][0]
    assert overdue_item["urgency"] == "overdue"
    assert overdue_item["hours_until"] < 0
    event_item = next(item for item in data["items"] if item["kind"] == "event")
    assert event_item["urgency"] == "due_soon"
    assert event_item["google_calendar_url"] is not None
    parsed = urlparse(event_item["google_calendar_url"])
    assert parsed.netloc == "calendar.google.com"
    assert parsed.path == "/calendar/render"
    query = parse_qs(parsed.query)
    assert query["action"] == ["TEMPLATE"]
    assert query["text"] == ["项目评审会议"]
    assert query["dates"][0].count("/") == 1
    assert "评审交付计划" in query["details"][0]
    assert "https://meet.example.com/room-1" in query["details"][0]

    extras = client.get("/api/v1/extractions", headers=headers)
    assert extras.status_code == 200
    serialized_event = next(
        item for item in extras.json()["events"] if item["id"] == meeting.id
    )
    assert serialized_event["google_calendar_url"] == event_item["google_calendar_url"]


def test_chat_search_export_auto_title_and_memory_scope_enabled(
    client, db_session, monkeypatch
):
    headers = _employee_headers(
        client, db_session, email="chatsuite@example.com", username="chatsuite"
    )
    _bind_mock(client, headers)
    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]

    global_memory = client.post(
        "/api/v1/chat/memories",
        headers=headers,
        json={"content": "全局偏好：回答保持简洁", "kind": "preference", "scope": "global"},
    )
    assert global_memory.status_code == 201, global_memory.text
    search_memory = client.post(
        "/api/v1/chat/memories",
        headers=headers,
        json={"content": "搜索场景记忆：优先引用合同邮件", "kind": "instruction", "scope": "search"},
    )
    assert search_memory.status_code == 201, search_memory.text
    disabled_memory = client.post(
        "/api/v1/chat/memories",
        headers=headers,
        json={
            "content": "已禁用记忆：不要注入",
            "kind": "fact",
            "scope": "global",
            "enabled": False,
        },
    )
    assert disabled_memory.status_code == 201, disabled_memory.text
    assert disabled_memory.json()["enabled"] is False

    captured: dict = {}

    def fake_chat_run_task(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="已根据上下文给出回答。",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=120, output_tokens=30),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_chat_run_task)
    sent = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "请帮我总结合同审批重点？顺便列出下一步"},
    )
    assert sent.status_code == 200, sent.text
    sent_data = sent.json()
    assert sent_data["conversation"]["title"] == "请帮我总结合同审批重点"
    assistant_usage = sent_data["assistant_message"]["usage"]
    assert assistant_usage["context_usage"]["window_tokens"] == 1_000_000
    assert assistant_usage["context_usage"]["estimated_input_tokens"] > 0
    system_prompt = captured["messages"][0]["content"]
    assert "全局偏好：回答保持简洁" in system_prompt
    assert "搜索场景记忆：优先引用合同邮件" in system_prompt
    assert "已禁用记忆：不要注入" not in system_prompt

    by_content = client.get(
        "/api/v1/chat/conversations", headers=headers, params={"q": "合同审批"}
    )
    assert by_content.status_code == 200
    assert [item["id"] for item in by_content.json()] == [conversation_id]
    by_title = client.get(
        "/api/v1/chat/conversations", headers=headers, params={"q": "帮我总结"}
    )
    assert [item["id"] for item in by_title.json()] == [conversation_id]
    no_match = client.get(
        "/api/v1/chat/conversations", headers=headers, params={"q": "不存在的关键词xyz"}
    )
    assert no_match.json() == []

    markdown = client.get(
        f"/api/v1/chat/conversations/{conversation_id}/export",
        headers=headers,
        params={"format": "markdown"},
    )
    assert markdown.status_code == 200, markdown.text
    assert "attachment" in markdown.headers["content-disposition"]
    assert ".md" in markdown.headers["content-disposition"]
    assert "# 请帮我总结合同审批重点" in markdown.text
    assert "你" in markdown.text and "AI 助手" in markdown.text
    assert "已根据上下文给出回答。" in markdown.text

    exported_json = client.get(
        f"/api/v1/chat/conversations/{conversation_id}/export",
        headers=headers,
        params={"format": "json"},
    )
    assert exported_json.status_code == 200
    json_detail = exported_json.json()
    assert json_detail["id"] == conversation_id
    assert len(json_detail["messages"]) == 2
    assert json_detail["messages"][1]["content"] == "已根据上下文给出回答。"

    updated_scope = client.patch(
        f"/api/v1/chat/memories/{search_memory.json()['id']}",
        headers=headers,
        json={"scope": "email"},
    )
    assert updated_scope.status_code == 200, updated_scope.text
    assert updated_scope.json()["scope"] == "email"
    updated_enabled = client.patch(
        f"/api/v1/chat/memories/{global_memory.json()['id']}",
        headers=headers,
        json={"enabled": False},
    )
    assert updated_enabled.status_code == 200
    assert updated_enabled.json()["enabled"] is False

    second = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "再补充一下风险点"},
    )
    assert second.status_code == 200, second.text
    second_prompt = captured["messages"][0]["content"]
    assert "全局偏好：回答保持简洁" not in second_prompt
    assert "搜索场景记忆：优先引用合同邮件" not in second_prompt
    assert "已禁用记忆：不要注入" not in second_prompt


def test_sync_notifications_gmail_watch_and_pubsub_webhook(
    client, db_session, monkeypatch
):
    import json

    from app.connectors.email.base import AccountContext
    from app.connectors.email.gmail import GmailConnector
    from app.core.config import get_settings
    from app.models.email import EmailAccount
    from app.services import email_account_service

    headers = _employee_headers(
        client, db_session, email="notify@example.com", username="notify"
    )
    account = _bind_mock(client, headers)
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    sync_data = synced.json()
    assert sync_data["notifications_created"] > 0
    notifications = client.get("/api/v1/notifications", headers=headers)
    assert notifications.status_code == 200
    items = notifications.json()
    assert len(items) == sync_data["notifications_created"]
    mail_items = [
        item
        for item in items
        if item["title"].startswith("新邮件：") or item["title"].startswith("紧急邮件：")
    ]
    assert len(mail_items) == len(items)
    assert all(item["resource_type"] == "email_thread" for item in mail_items)
    assert any("Acme" in item["title"] or "Kestrel" in item["title"] for item in mail_items)
    first_notification = items[0]
    read = client.post(
        f"/api/v1/notifications/{first_notification['id']}/read", headers=headers
    )
    assert read.status_code == 200
    assert read.json()["read_at"] is not None

    user = db_session.query(User).filter_by(email="notify@example.com").one()
    gmail_account = email_account_service.upsert_gmail_account(
        db_session,
        user,
        email_address="push.user@gmail.com",
        tokens={
            "access_token": "push-access",
            "refresh_token": "push-refresh",
            "expires_in": 3600,
        },
        scopes=["https://www.googleapis.com/auth/gmail.readonly"],
    )
    captured_watch: dict = {}

    original_watch = GmailConnector.watch

    def fake_gmail_watch(self, context, topic_name):
        captured_watch["topic"] = topic_name
        return {"history_id": "watch-777", "expiration": "1893456000000"}

    monkeypatch.setattr(GmailConnector, "watch", fake_gmail_watch)
    fake_email_settings = get_settings().model_copy(
        update={"gmail_pubsub_topic": "projects/demo/topics/gmail-push"}
    )
    monkeypatch.setattr(
        "app.services.email_account_service.get_settings", lambda: fake_email_settings
    )
    watch_response = client.post(
        f"/api/v1/email/accounts/{gmail_account.id}/watch", headers=headers
    )
    assert watch_response.status_code == 200, watch_response.text
    watch_data = watch_response.json()
    assert watch_data == {
        "account_id": gmail_account.id,
        "topic": "projects/demo/topics/gmail-push",
        "history_id": "watch-777",
        "expiration": "1893456000000",
    }
    assert captured_watch["topic"] == "projects/demo/topics/gmail-push"
    db_session.expire_all()
    refreshed = db_session.get(EmailAccount, gmail_account.id)
    assert refreshed is not None
    assert refreshed.provider_config["gmail_pubsub_topic"] == "projects/demo/topics/gmail-push"
    assert refreshed.provider_config["gmail_watch_history_id"] == "watch-777"

    monkeypatch.setattr(GmailConnector, "watch", original_watch)
    connector = GmailConnector()
    request_calls: list[dict] = []

    class _WatchResponse:
        def json(self):
            return {"historyId": "42", "expiration": "123456"}

    def fake_request(context, method, path, *, params=None, json_body=None):
        request_calls.append({"method": method, "path": path, "json_body": json_body})
        return _WatchResponse()

    monkeypatch.setattr(connector, "_request", fake_request)
    parsed_watch = connector.watch(
        AccountContext(account_id="acc", email_address="me@gmail.com"),
        "projects/demo/topics/gmail-push",
    )
    assert parsed_watch == {"history_id": "42", "expiration": "123456"}
    assert request_calls == [
        {
            "method": "POST",
            "path": "/watch",
            "json_body": {
                "topicName": "projects/demo/topics/gmail-push",
                "labelIds": ["INBOX"],
            },
        }
    ]

    webhook_settings = get_settings().model_copy(
        update={"gmail_pubsub_webhook_token": "webhook-secret"}
    )
    monkeypatch.setattr("app.api.v1.email.get_settings", lambda: webhook_settings)
    background_calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "app.api.v1.email.sync_account_in_background",
        lambda account_id, user_id: background_calls.append((account_id, user_id)),
    )
    payload = {
        "message": {
            "data": _b64url(
                json.dumps(
                    {"emailAddress": "push.user@gmail.com", "historyId": "999"}
                ).encode("utf-8")
            )
        }
    }
    no_token = client.post("/api/v1/email/webhooks/gmail", json=payload)
    assert no_token.status_code == 403
    wrong_token = client.post(
        "/api/v1/email/webhooks/gmail?token=wrong", json=payload
    )
    assert wrong_token.status_code == 403
    accepted = client.post(
        "/api/v1/email/webhooks/gmail?token=webhook-secret", json=payload
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json() == {
        "status": "accepted",
        "account_id": gmail_account.id,
        "history_id": "999",
    }
    assert background_calls == [(gmail_account.id, user.id)]

    unknown_payload = {
        "message": {
            "data": _b64url(
                json.dumps(
                    {"emailAddress": "missing@example.com", "historyId": "1"}
                ).encode("utf-8")
            )
        }
    }
    ignored = client.post(
        "/api/v1/email/webhooks/gmail?token=webhook-secret", json=unknown_payload
    )
    assert ignored.status_code == 200
    assert ignored.json() == {"status": "ignored", "reason": "account_not_found"}

    refreshed = db_session.get(EmailAccount, gmail_account.id)
    assert refreshed is not None
    refreshed.sync_enabled = False
    db_session.commit()
    disabled = client.post(
        "/api/v1/email/webhooks/gmail?token=webhook-secret", json=payload
    )
    assert disabled.status_code == 200
    assert disabled.json() == {"status": "ignored", "reason": "sync_disabled"}
    assert background_calls == [(gmail_account.id, user.id)]

    invalid = client.post(
        "/api/v1/email/webhooks/gmail?token=webhook-secret",
        json={"message": {"data": "not-base64-json"}},
    )
    assert invalid.status_code == 400


def test_analytics_overview_covers_triage_ocr_chat_and_usage(
    client, db_session, monkeypatch
):
    from app.models.usage import UsageLedger

    headers = _employee_headers(
        client, db_session, email="analytics@example.com", username="analyticsuser"
    )
    account = _bind_mock(client, headers)
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    messages = client.get(
        "/api/v1/email/messages",
        headers=headers,
        params={"account_ids": account["id"], "limit": 50},
    ).json()
    target = next(item for item in messages if "Kestrel" in item["subject"])

    def fake_triage_run_task(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text="category: normal\nreason: 模型判断 normal\nconfidence: 0.6",
            model="fake-priority",
            task_type=task,
            usage=ModelUsage(input_tokens=10, output_tokens=5),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_triage_run_task)
    triaged = client.post(
        f"/api/v1/email/messages/{target['id']}/triage", headers=headers
    )
    assert triaged.status_code == 200, triaged.text
    feedback = client.put(
        f"/api/v1/email/messages/{target['id']}/triage",
        headers=headers,
        json={
            "category": "urgent",
            "reason": "人工校准为紧急",
            "save_as_example": True,
            "scope": "user",
        },
    )
    assert feedback.status_code == 200, feedback.text

    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    assert created.status_code == 201
    conversation_id = created.json()["id"]

    def fake_chat_run_task(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text="看板测试回答。",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=60, output_tokens=15),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_chat_run_task)
    sent = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "看板上下文测试"},
    )
    assert sent.status_code == 200, sent.text

    user = db_session.query(User).filter_by(email="analytics@example.com").one()
    db_session.add(
        UsageLedger(
            user_id=user.id,
            model="deepseek-test",
            provider="mock",
            model_source="company",
            task_type="priority",
            input_tokens=500,
            output_tokens=200,
            total_tokens=700,
            cost_usd=0.12,
            ocr_pages=2,
        )
    )
    db_session.commit()

    response = client.get("/api/v1/analytics/overview", headers=headers)
    assert response.status_code == 200, response.text
    data = response.json()
    triage = data["triage"]
    assert triage["total_triaged"] >= 1
    assert triage["by_category"]["urgent"] >= 1
    assert triage["reviewed"] == 1
    assert triage["corrections"] == 1
    assert triage["model_accuracy_pct"] == 0.0
    assert triage["calibration_examples"] == 1

    ocr = data["ocr"]
    assert ocr["total_attachments"] >= 1
    assert ocr["by_status"].get("extracted", 0) >= 1
    assert ocr["success_rate_pct"] == 100.0

    chat = data["chat"]
    assert chat["conversations"] == 1
    assert chat["messages"] == 2
    assert chat["assistant_messages"] == 1
    assert chat["context_window_tokens"] == 1_000_000
    assert chat["context_samples"] == 1
    assert chat["avg_estimated_input_tokens"] > 0
    assert chat["max_estimated_input_tokens"] == chat["avg_estimated_input_tokens"]
    assert chat["truncated_contexts"] == 0
    assert chat["input_tokens"] == 60
    assert chat["output_tokens"] == 15

    usage = data["usage"]
    assert usage["calls"] == 1
    assert usage["total_tokens"] == 700
    assert usage["input_tokens"] == 500
    assert usage["output_tokens"] == 200
    assert usage["ocr_pages"] == 2
    assert abs(usage["cost_usd"] - 0.12) < 1e-6
    assert usage["by_task"][0]["task_type"] == "priority"
    assert usage["by_task"][0]["calls"] == 1
    assert any(item["model"] == "deepseek-test" for item in usage["by_model"])
