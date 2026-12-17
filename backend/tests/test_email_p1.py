from __future__ import annotations

from datetime import UTC, datetime

from app.services.user_service import create_user


def _employee_headers(client, db, *, email="alice@example.com", username="alice"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Alice Zhang",
        password="StrongPass!2026",
        role="employee",
    )
    db.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": "StrongPass!2026"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["authenticated"] is True
    return {"Authorization": f"Bearer {body['access_token']}"}


def _bind_mock(client, headers, email="demo@company.com", name="演示邮箱"):
    response = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": email,
            "display_name": name,
            "verify_connection": False,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_p1_email_inbox_search_ai_usage_flow(client, db_session):
    headers = _employee_headers(client, db_session)
    account1 = _bind_mock(client, headers, "demo3@company.com", "演示邮箱")
    assert account1["is_primary"] is True
    assert account1["is_default_send"] is True
    assert account1["capabilities"]["sync"] is True
    account2 = _bind_mock(client, headers, "finance-demo@company.com", "财务演示邮箱")
    assert account2["is_primary"] is False
    assert account2["is_default_send"] is False

    # Sync account 1 (initial + cursor dedupe)
    sync1 = client.post(f"/api/v1/email/accounts/{account1['id']}/sync", headers=headers, json={})
    assert sync1.status_code == 200, sync1.text
    sync_body = sync1.json()
    assert sync_body["folders_synced"] == 2
    assert sync_body["messages_created"] >= 8
    assert sync_body["threads_created"] >= 4
    assert sync_body["attachments_created"] >= 2

    sync_again = client.post(
        f"/api/v1/email/accounts/{account1['id']}/sync", headers=headers, json={}
    )
    assert sync_again.status_code == 200
    assert sync_again.json()["messages_created"] == 0

    sync2 = client.post(f"/api/v1/email/accounts/{account2['id']}/sync", headers=headers, json={})
    assert sync2.status_code == 200
    assert sync2.json()["messages_created"] >= 6

    accounts = client.get("/api/v1/email/accounts", headers=headers)
    assert accounts.status_code == 200
    assert len(accounts.json()) == 2

    folders = client.get("/api/v1/email/folders", headers=headers)
    assert folders.status_code == 200
    assert len(folders.json()) >= 4
    assert {item["role"] for item in folders.json()} >= {"inbox", "sent"}

    threads = client.get("/api/v1/email/threads", headers=headers)
    assert threads.status_code == 200
    thread_items = threads.json()
    assert len(thread_items) >= 8
    assert all(item["latest_message"] is not None for item in thread_items)
    account_ids_in_threads = {item["account_id"] for item in thread_items}
    assert account_ids_in_threads == {account1["id"], account2["id"]}

    first_thread = next(item for item in thread_items if item["account_id"] == account1["id"])
    detail = client.get(f"/api/v1/email/threads/{first_thread['id']}", headers=headers)
    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["messages"]
    assert detail_body["messages"][0]["body_text"]

    # Search: primary scope only returns primary account results.
    primary_search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "contract renewal", "scope": "primary", "limit": 10},
    )
    assert primary_search.status_code == 200, primary_search.text
    primary_results = primary_search.json()["results"]
    assert primary_results
    assert all(item["account_id"] == account1["id"] for item in primary_results)

    # Search all accounts with Chinese query works (CJK tokenizer bigrams).
    chinese_search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "付款审批", "scope": "all", "limit": 10},
    )
    assert chinese_search.status_code == 200
    assert chinese_search.json()["results"]
    assert any(item["account_id"] == account2["id"] for item in chinese_search.json()["results"])

    # Selected scope requires owned account ids.
    selected_search = client.post(
        "/api/v1/email/search",
        headers=headers,
        json={"query": "invoice", "scope": "selected", "account_ids": [account2["id"]]},
    )
    assert selected_search.status_code == 200
    assert all(item["account_id"] == account2["id"] for item in selected_search.json()["results"])

    # Triage, thread summary, ask and digest (mock model provider).
    message_id = primary_results[0]["message_id"]
    triage = client.post(f"/api/v1/email/messages/{message_id}/triage", headers=headers)
    assert triage.status_code == 200, triage.text
    triage_body = triage.json()
    assert triage_body["category"] in {"urgent", "normal", "ignore"}
    assert triage_body["reason"]
    assert triage_body["confidence"] is not None
    assert triage_body["usage"]["total_tokens"] > 0

    summary = client.post(
        f"/api/v1/email/threads/{first_thread['id']}/summary", headers=headers
    )
    assert summary.status_code == 200, summary.text
    assert "Mock thread summary" in summary.json()["summary"]
    detail_after = client.get(f"/api/v1/email/threads/{first_thread['id']}", headers=headers)
    assert detail_after.json()["summary"]

    ask = client.post(
        "/api/v1/email/ask",
        headers=headers,
        json={"question": "What is the contract renewal deadline?", "scope": "all"},
    )
    assert ask.status_code == 200, ask.text
    ask_body = ask.json()
    assert ask_body["answer"]
    assert ask_body["citations"]
    assert ask_body["model"] == "deepseek-chat"
    assert ask_body["usage"]["total_tokens"] > 0

    today = datetime.now(UTC).date().isoformat()
    digest = client.post(
        "/api/v1/email/digest",
        headers=headers,
        json={"day": today, "scope": "all"},
    )
    assert digest.status_code == 200, digest.text
    assert digest.json()["digest"]
    assert digest.json()["message_count"] >= 1

    usage = client.get("/api/v1/usage", headers=headers)
    assert usage.status_code == 200
    usage_body = usage.json()
    assert usage_body["calls"] >= 4
    assert usage_body["total_tokens"] > 0
    assert usage_body["input_token_limit"] > 0
    task_types = {item["task_type"] for item in usage_body["by_task"]}
    assert {"priority", "summary", "email_qa"} <= task_types

    # Account ordering / primary/default switching.
    patched = client.patch(
        f"/api/v1/email/accounts/{account2['id']}",
        headers=headers,
        json={"is_primary": True, "is_default_send": True},
    )
    assert patched.status_code == 200
    assert patched.json()["is_primary"] is True
    accounts_after = client.get("/api/v1/email/accounts", headers=headers).json()
    primary_ids = [item["id"] for item in accounts_after if item["is_primary"]]
    assert primary_ids == [account2["id"]]

    # Deleting primary account promotes remaining account.
    deleted = client.delete(f"/api/v1/email/accounts/{account2['id']}", headers=headers)
    assert deleted.status_code == 200
    remaining = client.get("/api/v1/email/accounts", headers=headers).json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == account1["id"]
    assert remaining[0]["is_primary"] is True
    assert remaining[0]["is_default_send"] is True

    # Cross-user isolation.
    other_headers = _employee_headers(
        client, db_session, email="bob@example.com", username="bob"
    )
    cross_thread = client.get(f"/api/v1/email/threads/{first_thread['id']}", headers=other_headers)
    assert cross_thread.status_code == 404
    cross_folders = client.get(
        "/api/v1/email/folders",
        headers=other_headers,
        params={"account_ids": account1["id"]},
    )
    assert cross_folders.status_code == 403
    cross_search = client.post(
        "/api/v1/email/search",
        headers=other_headers,
        json={"query": "contract", "scope": "selected", "account_ids": [account1["id"]]},
    )
    assert cross_search.status_code == 403


def test_mailbox_limit_and_imap_binding_without_network(client, db_session):
    headers = _employee_headers(client, db_session, email="carol@example.com", username="carol")
    for index in range(5):
        _bind_mock(client, headers, f"demo{index}@company.com", f"Demo {index}")
    sixth = client.post(
        "/api/v1/email/accounts",
        headers=headers,
        json={
            "provider": "mock",
            "email_address": "demo5@company.com",
            "display_name": "Demo 5",
            "verify_connection": False,
        },
    )
    assert sixth.status_code == 400
    assert sixth.json()["error"]["code"] == "mailbox_limit_reached"

    # IMAP binding with profile and verify_connection=false (no network).
    headers2 = _employee_headers(client, db_session, email="dave@example.com", username="dave")
    imap_response = client.post(
        "/api/v1/email/accounts",
        headers=headers2,
        json={
            "provider": "imap",
            "email_address": "dave@aliyun-example.com",
            "display_name": "Aliyun Mail",
            "provider_profile": "alibaba",
            "password": "auth-code-secret",
            "verify_connection": False,
        },
    )
    assert imap_response.status_code == 201, imap_response.text
    account = imap_response.json()
    assert account["provider"] == "imap"
    assert account["provider_config"]["imap_host"] == "imap.qiye.aliyun.com"
    assert "credentials_encrypted" not in account
    assert "auth-code-secret" not in str(account)

    # Personal QQ mailbox preset and custom IMAP host binding.
    qq_response = client.post(
        "/api/v1/email/accounts",
        headers=headers2,
        json={
            "provider": "imap",
            "email_address": "dave@qq.com",
            "display_name": "Personal QQ Mail",
            "provider_profile": "qq_personal",
            "password": "qq-auth-code-secret",
            "verify_connection": False,
        },
    )
    assert qq_response.status_code == 201, qq_response.text
    qq_account = qq_response.json()
    assert qq_account["provider_config"]["profile"] == "qq_personal"
    assert qq_account["provider_config"]["imap_host"] == "imap.qq.com"
    assert "qq-auth-code-secret" not in str(qq_account)

    custom_response = client.post(
        "/api/v1/email/accounts",
        headers=headers2,
        json={
            "provider": "imap",
            "email_address": "dave@custom-mail.example.com",
            "display_name": "Custom IMAP",
            "imap_host": "imap.custom-mail.example.com",
            "imap_port": 993,
            "imap_ssl": True,
            "password": "custom-auth-code-secret",
            "verify_connection": False,
        },
    )
    assert custom_response.status_code == 201, custom_response.text
    custom_account = custom_response.json()
    assert custom_account["provider_config"]["imap_host"] == "imap.custom-mail.example.com"
    assert custom_account["provider_config"]["imap_port"] == 993


def test_email_profiles_endpoint(client, db_session):
    headers = _employee_headers(client, db_session, email="erin@example.com", username="erin")
    response = client.get("/api/v1/email/providers", headers=headers)
    assert response.status_code == 200
    providers = {item["provider"]: item for item in response.json()}
    assert {"mock", "gmail", "imap"} <= set(providers)
    profile_names = {item["name"] for item in providers["imap"]["profiles"]}
    assert {"qq_personal", "netease_163_personal", "netease_126_personal", "gmail"} <= profile_names
    assert len(providers["imap"]["profiles"]) >= 5
    assert providers["mock"]["configured"] is True
    assert isinstance(providers["gmail"]["configured"], bool)
