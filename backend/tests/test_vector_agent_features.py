from __future__ import annotations

from datetime import timedelta

from app.agent.tool_protocol import format_tool_call
from app.core.time import utc_now
from app.core.types import ToolCall
from app.models.chat import ChatMessage
from app.models.email import EmailMessage
from app.models.retrieval import EmailEmbedding
from app.models.user import User
from app.services import vector_index_service
from app.services.model_service import ModelTaskResult, ModelUsage
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="vector@example.com", username="vector"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Vector User",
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


def _bind_mock(client, headers, *, email="vector-demo@company.com"):
    created = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": email,
            "display_name": "Vector Mock",
            "verify_connection": False,
            "is_default_send": True,
        },
    )
    assert created.status_code == 201, created.text
    return created.json()


def _fake_chat(text: str):
    def fake(db, *, task, messages, **kwargs):
        return ModelTaskResult(
            text=text,
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=30, output_tokens=10),
        )

    return fake


def test_sync_indexes_messages_and_delete_removes_vectors(client, db_session):
    headers = _employee_headers(client, db_session, email="vecsync@example.com", username="vecsync")
    account = _bind_mock(client, headers, email="vec-sync@company.com")
    synced = client.post(
        f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={}
    )
    assert synced.status_code == 200, synced.text
    assert synced.json()["vectors_indexed"] > 0
    message_count = db_session.query(EmailMessage).filter_by(account_id=account["id"]).count()
    vector_count = db_session.query(EmailEmbedding).filter_by(account_id=account["id"]).count()
    assert message_count > 0
    assert vector_count == message_count

    vector_account = _bind_mock(client, headers, email="vec-only@company.com")
    custom = EmailMessage(
        account_id=vector_account["id"],
        provider_message_id="vector-custom-1",
        from_address="travel@company.com",
        from_name="Travel Desk",
        subject="Travel reimbursement policy",
        body_text="Hotel and flight limits are 500 USD per trip.",
        snippet="Hotel and flight limits are 500 USD per trip.",
        sent_at=utc_now(),
    )
    db_session.add(custom)
    db_session.flush()
    custom_id = custom.id
    vector_index_service.index_message(db_session, custom)
    db_session.commit()
    vector_scope = {
        "query": "差旅报销标准",
        "scope": "selected",
        "account_ids": [vector_account["id"]],
        "limit": 10,
    }

    vector_search = client.post(
        "/api/v1/email/search", headers=headers, json=vector_scope
    )
    assert vector_search.status_code == 200, vector_search.text
    results = vector_search.json()["results"]
    assert results
    assert results[0]["message_id"] == custom_id

    trashed = client.delete(f"/api/v1/email/messages/{custom_id}", headers=headers)
    assert trashed.status_code == 200, trashed.text
    assert (
        db_session.query(EmailEmbedding).filter_by(message_id=custom_id).one_or_none()
        is None
    )
    hidden = client.post(
        "/api/v1/email/search", headers=headers, json=vector_scope
    )
    assert all(item["message_id"] != custom_id for item in hidden.json()["results"])

    restored = client.post(f"/api/v1/trash/{custom_id}/restore", headers=headers)
    assert restored.status_code == 200, restored.text
    db_session.expire_all()
    assert (
        db_session.query(EmailEmbedding).filter_by(message_id=custom_id).one_or_none()
        is not None
    )
    visible = client.post(
        "/api/v1/email/search", headers=headers, json=vector_scope
    )
    assert visible.json()["results"]
    assert visible.json()["results"][0]["message_id"] == custom_id

    # Permanent deletion also removes the vector row.
    client.delete(f"/api/v1/email/messages/{custom_id}", headers=headers)
    permanent = client.delete(
        f"/api/v1/trash/{custom_id}", headers=headers, params={"confirm": "true"}
    )
    assert permanent.status_code == 200, permanent.text
    db_session.expire_all()
    assert (
        db_session.query(EmailEmbedding).filter_by(message_id=custom_id).one_or_none()
        is None
    )


def test_chat_uses_tools_without_auto_referencing_and_records_history(
    client, db_session, monkeypatch
):
    headers = _employee_headers(client, db_session, email="vectool@example.com", username="vectool")
    account = _bind_mock(client, headers, email="vec-tool@company.com")
    client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]
    captured: dict = {}

    def fake(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="我通过检索工具找到了相关邮件。",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=30, output_tokens=10),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake)
    sent = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "帮我搜索关于合同续约的邮件"},
    )
    assert sent.status_code == 200, sent.text
    body = sent.json()
    assert body["intent"] == "email_search"
    assert body["tool_calls"]
    assert body["tool_calls"][0]["name"] == "search_emails"
    assert body["tool_calls"][0]["status"] == "ok"
    # Tool results are internal evidence; references remain user-controlled.
    assert body["referenced_messages"] == []
    assert body["referenced_files"] == []
    assert body["citations"] == []
    assert body["user_message"]["referenced_message_ids"] == []
    assert body["assistant_message"]["tool_calls"][0]["name"] == "search_emails"
    system_prompt = captured["messages"][0]["content"]
    assert "Tool observations:" in system_prompt
    assert "internal evidence" in system_prompt.lower()

    detail = client.get(
        f"/api/v1/chat/conversations/{conversation_id}", headers=headers
    ).json()
    assert detail["messages"][-1]["tool_calls"][0]["name"] == "search_emails"

    history = client.get("/api/v1/email/search-history", headers=headers)
    assert history.status_code == 200, history.text
    items = history.json()
    assert any(item["query"] == "帮我搜索关于合同续约的邮件" and item["kind"] == "chat" for item in items)

    search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "contract renewal", "scope": "all", "limit": 5},
    )
    assert search.status_code == 200
    ask = client.post(
        "/api/v1/email/ask",
        headers=headers,
        json={"question": "What is the contract renewal deadline?", "scope": "all"},
    )
    assert ask.status_code == 200, ask.text
    items = client.get(
        "/api/v1/email/search-history", headers=headers, params={"limit": 10}
    ).json()
    kinds = {item["kind"] for item in items}
    assert {"search", "qa", "chat"} <= kinds

    cleared = client.delete("/api/v1/email/search-history", headers=headers)
    assert cleared.status_code == 200
    assert client.get("/api/v1/email/search-history", headers=headers).json() == []


def test_chat_model_tool_call_loop_and_save_memory_tool(client, db_session, monkeypatch):
    headers = _employee_headers(client, db_session, email="toolloop@example.com", username="toolloop")
    account = _bind_mock(client, headers, email="vec-loop@company.com")
    client.post(f"/api/v1/email/accounts/{account['id']}/sync", headers=headers, json={})
    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    conversation_id = created.json()["id"]

    replies = [
        format_tool_call(
            "",
            ToolCall(name="search_emails", args={"query": "contract renewal", "limit": 2}),
        ),
        "已根据工具结果整理相关邮件。",
    ]
    calls = {"count": 0}

    def fake_tool_loop(db, *, task, messages, **kwargs):
        calls["count"] += 1
        return ModelTaskResult(
            text=replies.pop(0),
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=20, output_tokens=10),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_tool_loop)
    response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "What does the contract say?"},
    )
    assert response.status_code == 200, response.text
    assert calls["count"] == 2
    body = response.json()
    assert body["tool_calls"][0]["name"] == "search_emails"
    assert body["assistant_message"]["content"] == "已根据工具结果整理相关邮件。"
    assert body["referenced_messages"] == []

    # Explicit "remember" commands use the save_memory tool.
    monkeypatch.setattr(
        "app.services.chat_service.run_task", _fake_chat("好的，已经记住。")
    )
    memory_response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "请记住：以后都用中文简洁回复"},
    )
    assert memory_response.status_code == 200, memory_response.text
    memory_body = memory_response.json()
    assert memory_body["intent"] == "save_memory"
    assert memory_body["tool_calls"][0]["name"] == "save_memory"
    memories = client.get("/api/v1/chat/memories", headers=headers).json()
    assert any("以后都用中文简洁回复" in item["content"] for item in memories)


def test_context_manager_compresses_old_history_with_tool_definitions(
    client, db_session, monkeypatch
):
    headers = _employee_headers(client, db_session, email="ctxmgmt@example.com", username="ctxmgmt")
    _bind_mock(client, headers, email="ctx-mgmt@company.com")
    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all"},
    )
    conversation_id = created.json()["id"]
    user = db_session.query(User).filter_by(email="ctxmgmt@example.com").one()
    base = utc_now()
    for index in range(18):
        db_session.add(
            ChatMessage(
                conversation_id=conversation_id,
                user_id=user.id,
                role="user" if index % 2 == 0 else "assistant",
                content=f"history turn {index} " + "x" * 1600,
                created_at=base + timedelta(seconds=index),
            )
        )
    db_session.commit()

    from app.core.config import get_settings

    fake_settings = get_settings().model_copy(
        update={
            "chat_context_window_tokens": 4096,
            "chat_max_output_tokens": 512,
            "chat_email_excerpt_chars": 1200,
            "chat_attachment_excerpt_chars": 1200,
        }
    )
    monkeypatch.setattr("app.services.chat_service.get_settings", lambda: fake_settings)
    captured: dict = {}

    def fake(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="已压缩上下文后回答。",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=20, output_tokens=8),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake)
    response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "hi"},
    )
    assert response.status_code == 200, response.text
    usage = response.json()["context_usage"]
    assert usage["compression_triggered"] is True
    assert usage["history_compressed"] is True
    assert usage["compressed_messages"] > 0
    assert usage["conversation_summary_tokens"] > 0
    assert usage["tool_schema_tokens"] > 0
    assert usage["remaining_tokens"] >= 0
    assert usage["estimated_input_tokens"] <= usage["input_budget_tokens"]
    assert usage["history_messages_included"] < usage["history_messages_total"]
    prompt = captured["messages"][0]["content"]
    assert "Summary of" in prompt
    assert "Tool definitions:" in prompt
    assert captured["messages"][-1]["content"] == "Question: hi"
