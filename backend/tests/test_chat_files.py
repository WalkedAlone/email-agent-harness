from __future__ import annotations

from app.services.model_service import ModelTaskResult, ModelUsage
from app.services.user_service import create_user


def _employee_headers(client, db, *, email="chatfile@example.com", username="chatfile"):
    create_user(
        db,
        email=email,
        username=username,
        full_name="Chat File User",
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


def test_chat_file_upload_library_and_reference(client, db_session, monkeypatch):
    headers = _employee_headers(
        client, db_session, email="chatfile1@example.com", username="chatfile1"
    )
    other_headers = _employee_headers(
        client, db_session, email="chatfile2@example.com", username="chatfile2"
    )
    content = b"Project Phoenix launch date is 2026-12-30 and budget is 88,000 CNY."
    uploaded = client.post(
        "/api/v1/chat/files",
        headers=headers,
        files={"file": ("project-notes.txt", content, "text/plain")},
    )
    assert uploaded.status_code == 201, uploaded.text
    file_body = uploaded.json()
    file_id = file_body["id"]
    assert file_body["filename"] == "project-notes.txt"
    assert file_body["extraction_status"] == "extracted"
    assert file_body["source"] == "upload"
    assert file_body["text_chars"] == len(content)

    listed = client.get("/api/v1/chat/files", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == file_id for item in listed.json())
    filtered = client.get(
        "/api/v1/chat/files", headers=headers, params={"q": "project-notes"}
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    downloaded = client.get(
        f"/api/v1/chat/files/{file_id}/download", headers=headers
    )
    assert downloaded.status_code == 200
    assert downloaded.content == content

    assert (
        client.get(f"/api/v1/chat/files/{file_id}/download", headers=other_headers).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/chat/files/{file_id}", headers=other_headers).status_code
        == 404
    )

    created = client.post(
        "/api/v1/chat/conversations",
        headers=headers,
        json={"kind": "search", "scope": "all", "title": "文件问答"},
    )
    assert created.status_code == 201, created.text
    conversation_id = created.json()["id"]

    captured: dict = {}

    def fake_chat_run_task(db, *, task, messages, **kwargs):
        captured["messages"] = messages
        return ModelTaskResult(
            text="根据文件，上线日期是 2026-12-30，预算是 88,000 CNY [file:project-notes.txt]",
            model="fake-chat",
            task_type=task,
            usage=ModelUsage(input_tokens=50, output_tokens=12),
        )

    monkeypatch.setattr("app.services.chat_service.run_task", fake_chat_run_task)
    response = client.post(
        f"/api/v1/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={
            "content": "文件里项目预算和上线日期是什么？",
            "reference_file_ids": [file_id],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    system_prompt = captured["messages"][0]["content"]
    assert "project-notes.txt" in system_prompt
    assert "88,000 CNY" in system_prompt
    assert "[file 1] file_id:" in system_prompt
    assert body["context_usage"]["referenced_file_count"] == 1
    assert body["context_usage"]["file_context_tokens"] > 0
    assert body["referenced_files"][0]["id"] == file_id
    assert body["user_message"]["referenced_file_ids"] == [file_id]
    assert body["assistant_message"]["referenced_files"][0]["filename"] == "project-notes.txt"

    detail = client.get(
        f"/api/v1/chat/conversations/{conversation_id}", headers=headers
    )
    assert detail.status_code == 200
    assistant = detail.json()["messages"][-1]
    assert assistant["referenced_file_ids"] == [file_id]
    assert assistant["referenced_files"][0]["id"] == file_id

    other_conversation = client.post(
        "/api/v1/chat/conversations",
        headers=other_headers,
        json={"kind": "search", "scope": "all"},
    )
    forbidden = client.post(
        f"/api/v1/chat/conversations/{other_conversation.json()['id']}/messages",
        headers=other_headers,
        json={"content": "引用别人的文件", "reference_file_ids": [file_id]},
    )
    assert forbidden.status_code == 404

    deleted = client.delete(f"/api/v1/chat/files/{file_id}", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/v1/chat/files", headers=headers).json() == []


def test_chat_file_upload_rejects_executables_and_unsupported(client, db_session):
    headers = _employee_headers(
        client, db_session, email="chatfilereject@example.com", username="chatfilereject"
    )
    executable = client.post(
        "/api/v1/chat/files",
        headers=headers,
        files={"file": ("malware.exe", b"MZ executable", "application/octet-stream")},
    )
    assert executable.status_code == 400
    assert executable.json()["error"]["code"] == "file_type_blocked"

    unsupported = client.post(
        "/api/v1/chat/files",
        headers=headers,
        files={"file": ("archive.zip", b"PK\x03\x04 data", "application/zip")},
    )
    assert unsupported.status_code == 400
    assert unsupported.json()["error"]["code"] in {"file_rejected", "unsupported_file_type"}
    assert client.get("/api/v1/chat/files", headers=headers).json() == []
