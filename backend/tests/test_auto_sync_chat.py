from __future__ import annotations

from app.llm.gateway import ModelUsage
from app.services.model_service import ModelTaskResult
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="autochat@example.com", username="autochat"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Auto Chat",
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


def _bind_mock(client, headers, *, email="verify-ui@company.com"):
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


def test_sync_auto_triage_summary_and_extraction(client, db_session, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("HARNESS_AUTO_ANALYZE_NEW_MESSAGES", "true")
    get_settings.cache_clear()
    headers = _employee_headers(client, db_session)
    account = _bind_mock(client, headers)
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    body = synced.json()
    assert body["auto_triaged"] >= 1
    assert body["auto_summarized"] >= 1
    assert body["tasks_created"] >= 1

    messages = client.get(
        "/api/v1/email/messages",
        headers=headers,
        params={"account_ids": account["id"], "limit": 50},
    ).json()
    assert any(item["triage_category"] for item in messages)
    threads = client.get("/api/v1/email/threads", headers=headers).json()
    assert any(item["summary"] for item in threads)
    extractions = client.get("/api/v1/extractions", headers=headers).json()
    assert extractions["tasks"]
    assert all(item["status"] == "candidate" for item in extractions["tasks"])


def test_auto_sync_cycle_receives_new_messages(client, db_session, monkeypatch):
    from app.core.config import get_settings
    from app.services.auto_sync_service import run_auto_sync_cycle

    monkeypatch.setenv("HARNESS_AUTO_SYNC_ENABLED", "true")
    get_settings.cache_clear()
    headers = _employee_headers(client, db_session)
    _bind_mock(client, headers, email="autocycle@company.com")
    summary = run_auto_sync_cycle()
    assert summary["accounts_total"] == 1
    assert summary["accounts_synced"] == 1
    assert summary["messages_created"] >= 1
    messages = client.get("/api/v1/email/messages", headers=headers).json()
    assert messages


def test_chat_memory_email_context_and_reference_limit(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session)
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
    assert len(messages) >= 10
    message_ids = [item["id"] for item in messages]

    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]

    first = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={
            "content": "Summarize these emails",
            "reference_message_ids": message_ids[:2],
            "save_to_long_term_memory": True,
        },
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["assistant_message"]["content"]
    assert len(first_body["referenced_messages"]) == 2
    assert first_body["citations"]
    assert first_body["conversation"]["title"] == "Summarize these emails"

    detail = client.get(
        f"/api/v1/chat/conversations/{conversation_id}", headers=headers
    ).json()
    assert [item["role"] for item in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["citations"]

    memories = client.get("/api/v1/chat/memories", headers=headers).json()
    assert len(memories) == 1
    assert memories[0]["content"] == "Summarize these emails"

    too_many = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={
            "content": "Too many references",
            "reference_message_ids": [*message_ids, "extra-id-1", "extra-id-2"],
        },
    )
    assert too_many.status_code == 400
    assert too_many.json()["error"]["code"] == "too_many_reference_emails"

    captured: dict = {}

    def fake_run_task(db, *, task, messages, **kwargs):
        captured["task"] = task
        captured["messages"] = messages
        return ModelTaskResult(
            text=f"Answer with citation [{message_ids[0]}]",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=12, output_tokens=6),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_run_task)
    second = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={
            "content": "Follow up question",
            "reference_message_ids": message_ids[:2],
        },
    )
    assert second.status_code == 200, second.text
    assert captured["task"] == "chat"
    sent_messages = captured["messages"]
    system_prompt = sent_messages[0]["content"]
    assert "Summarize these emails" in system_prompt
    assert f"message_id: {message_ids[0]}" in system_prompt
    assert any(
        item["role"] == "user" and item["content"] == "Summarize these emails"
        for item in sent_messages[1:-1]
    )
    assert any(
        item["role"] == "assistant" and item["content"]
        for item in sent_messages[1:-1]
    )
    assert sent_messages[-1]["content"] == "Question: Follow up question"
    assert second.json()["assistant_message"]["citations"]
    assert second.json()["assistant_message"]["model"] == "fake-chat"


def test_email_conversation_context_and_isolation(client, db_session):
    headers = _employee_headers(client, db_session)
    account = _bind_mock(client, headers)
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    threads = client.get("/api/v1/email/threads", headers=headers).json()
    thread = next(item for item in threads if (item["message_count"] or 0) >= 2)

    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "email", "thread_id": thread["id"]},
    )
    assert created.status_code == 201, created.text
    conversation = created.json()
    assert conversation["kind"] == "email"
    assert conversation["thread_id"] == thread["id"]
    assert conversation["title"]

    replied = client.post(
        f"/api/v1/chat/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": "What happened in this thread?"},
    )
    assert replied.status_code == 200, replied.text
    assert len(replied.json()["referenced_messages"]) == thread["message_count"]

    message_conversation = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "email", "message_id": thread["latest_message"]["id"]},
    )
    assert message_conversation.status_code == 201
    single = client.post(
        f"/api/v1/chat/conversations/{message_conversation.json()['id']}/messages",
        headers=headers,
        json={"content": "Explain this email"},
    )
    assert single.status_code == 200
    assert len(single.json()["referenced_messages"]) == 1

    other_headers = _employee_headers(
        client, db_session, email="otherchat@example.com", username="otherchat"
    )
    assert (
        client.get(
            f"/api/v1/chat/conversations/{conversation['id']}", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/chat/conversations/{conversation['id']}/messages",
            headers=other_headers,
            json={"content": "Hijack"},
        ).status_code
        == 404
    )


def test_chat_memory_crud(client, db_session):
    headers = _employee_headers(client, db_session)
    created = client.post(
        "/api/v1/chat/memories",
        headers=headers,
        json={"content": "Always reply in Chinese", "kind": "preference"},
    )
    assert created.status_code == 201, created.text
    memory_id = created.json()["id"]
    updated = client.patch(
        f"/api/v1/chat/memories/{memory_id}",
        headers=headers,
        json={"content": "Always reply in concise Chinese", "kind": "instruction"},
    )
    assert updated.status_code == 200
    assert updated.json()["content"] == "Always reply in concise Chinese"
    assert updated.json()["kind"] == "instruction"
    listed = client.get("/api/v1/chat/memories", headers=headers).json()
    assert any(item["id"] == memory_id for item in listed)
    deleted = client.delete(f"/api/v1/chat/memories/{memory_id}", headers=headers)
    assert deleted.status_code == 200
    assert all(
        item["id"] != memory_id
        for item in client.get("/api/v1/chat/memories", headers=headers).json()
    )
    other_headers = _employee_headers(
        client, db_session, email="memoryother@example.com", username="memoryother"
    )
    assert (
        client.delete(f"/api/v1/chat/memories/{memory_id}", headers=other_headers).status_code
        == 404
    )
