from __future__ import annotations

from app.core.time import utc_now
from app.models.email import Attachment, EmailMessage
from app.services.model_service import ModelTaskResult, ModelUsage
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="hybrid@example.com", username="hybrid"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Hybrid User",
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


def _bind_mock(client, headers, *, email="hybrid-demo@company.com"):
    created = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": email,
            "display_name": "Hybrid Mock",
            "verify_connection": False,
            "is_default_send": True,
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def test_email_search_and_qa_use_hybrid_retrieval(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session)
    account = _bind_mock(client, headers)
    messages = [
        EmailMessage(
            account_id=account["id"],
            provider_message_id="hybrid-subject",
            from_address="hr@company.com",
            from_name="People Team",
            subject="Annual leave carryover policy",
            body_text="Employees can carry over up to 5 days of annual leave into next year.",
            snippet="Employees can carry over up to 5 days.",
            sent_at=utc_now(),
            is_read=False,
        ),
        EmailMessage(
            account_id=account["id"],
            provider_message_id="hybrid-scattered",
            from_address="news@company.com",
            from_name="Company News",
            subject="Weekly newsletter",
            body_text=(
                "The policy team will leave the annual report review to finance; "
                "carry your badge and join the meeting."
            ),
            snippet="The policy team will leave the annual report review.",
            sent_at=utc_now(),
            is_read=False,
        ),
        EmailMessage(
            account_id=account["id"],
            provider_message_id="hybrid-chinese",
            from_address="finance@company.com",
            from_name="财务部",
            subject="付款审批流程",
            body_text="请财务确认后提交付款申请，审批流程见附件。",
            snippet="请财务确认后提交付款申请。",
            sent_at=utc_now(),
            is_read=False,
        ),
        EmailMessage(
            account_id=account["id"],
            provider_message_id="hybrid-chinese-distractor",
            from_address="notice@company.com",
            from_name="通知",
            subject="每周通知",
            body_text="付款需要审批，审批完成后再付款。",
            snippet="付款需要审批。",
            sent_at=utc_now(),
            is_read=False,
        ),
    ]
    db_session.add_all(messages)
    db_session.flush()
    attachment = Attachment(
        message_id=messages[0].id,
        account_id=account["id"],
        provider_attachment_id="hybrid-att-1",
        filename="carryover-guide.txt",
        mime_type="text/plain",
        size_bytes=10,
        scan_status="clean",
        extraction_status="extracted",
        extracted_text="Annual leave carryover exceptions require director approval.",
    )
    db_session.add(attachment)
    db_session.commit()

    search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={
            "query": "What is the annual leave carryover policy?",
            "scope": "all",
            "limit": 5,
        },
    )
    assert search.status_code == 200, search.text
    results = search.json()["results"]
    assert results
    assert results[0]["message_id"] == messages[0].id
    assert 0 < results[0]["score"] <= 1

    chinese_search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "付款审批", "scope": "all", "limit": 5},
    )
    assert chinese_search.status_code == 200, chinese_search.text
    chinese_results = chinese_search.json()["results"]
    assert chinese_results
    assert chinese_results[0]["message_id"] == messages[2].id

    attachment_search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "director approval carryover exception", "scope": "all", "limit": 5},
    )
    assert attachment_search.status_code == 200, attachment_search.text
    attachment_results = attachment_search.json()["results"]
    assert attachment_results
    assert attachment_results[0]["message_id"] == messages[0].id

    def fake_qa_run_task(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text=f"依据邮件 [{attachment.id}] 信息。",  # citation extraction falls back to top results
            model="mock-qa",
            task_type=task,
            usage=ModelUsage(input_tokens=10, output_tokens=5),
        )

    monkeypatch.setattr("app.services.email_ai_service.run_task", fake_qa_run_task)
    ask = client.post(
        "/api/v1/email/ask",
        headers=headers,
        json={
            "question": "What is the annual leave carryover policy?",
            "scope": "all",
            "limit": 3,
        },
    )
    assert ask.status_code == 200, ask.text
    ask_body = ask.json()
    assert ask_body["citations"]
    assert ask_body["citations"][0]["message_id"] == messages[0].id
    assert ask_body["answer"]
