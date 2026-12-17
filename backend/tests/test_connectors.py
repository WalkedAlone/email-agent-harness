from __future__ import annotations

import base64
from datetime import timedelta

from app.connectors.email.base import AccountContext, FolderInfo
from app.connectors.email.imap import ImapConnector, parse_raw_message
from app.connectors.email.mock import MockEmailConnector
from app.connectors.email.profiles import resolve_imap_config
from app.core.time import utc_now


def _create_employee(db, email: str = "alice@example.com", username: str = "alice"):
    from app.services.user_service import create_user

    return create_user(
        db,
        email=email,
        username=username,
        full_name="Alice",
        password="StrongPass!2026",
        role="employee",
    )


def _login(client, db, email: str = "alice@example.com", username: str = "alice"):
    _create_employee(db, email, username)
    db.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": email, "password": "StrongPass!2026"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["authenticated"] is True
    return {"Authorization": f"Bearer {body['access_token']}"}


def test_imap_raw_message_parsing_with_gbk_and_rfc2047():
    subject_raw = base64.b64encode("测试主题".encode("gbk")).decode("ascii")
    raw = (
        f"From: =?UTF-8?B?{base64.b64encode('王敏'.encode()).decode()}?= <wang@example.com>\r\n"
        "To: alice@example.com\r\n"
        f"Subject: =?gbk?B?{subject_raw}?=\r\n"
        "Date: Mon, 15 Dec 2026 08:00:00 +0000\r\n"
        "Message-ID: <abc-123@example.com>\r\n"
        "References: <root-1@example.com>\r\n"
        "Content-Type: text/plain; charset=gbk\r\n"
        "Content-Transfer-Encoding: base64\r\n\r\n"
        f"{base64.b64encode('邮件正文内容 123'.encode('gbk')).decode()}\r\n"
    ).encode()
    message = parse_raw_message(raw, uid="42")
    assert message.provider_message_id == "42"
    assert message.provider_thread_id == "root-1@example.com"
    assert message.subject == "测试主题"
    assert message.from_name == "王敏"
    assert message.from_address == "wang@example.com"
    assert "邮件正文内容 123" in message.body_text
    assert message.references == ["root-1@example.com"]
    assert message.rfc_message_id == "abc-123@example.com"


def test_imap_parser_cleans_html_entities_and_nbsp():
    raw = (
        "From: HR <hr@example.com>\r\n"
        "To: alice@example.com\r\n"
        "Subject: 面试邀请\r\n"
        "Date: Tue, 24 Nov 2026 15:40:00 +0800\r\n"
        "Content-Type: text/html; charset=utf-8\r\n\r\n"
        "<html><body><p>洪智伟&nbsp;您好&amp;nbsp;请参加面试</p></body></html>"
    ).encode()
    message = parse_raw_message(raw, uid="7")
    assert "洪智伟 您好" in message.body_text
    assert "&nbsp;" not in message.body_text
    assert "&amp;nbsp;" not in message.body_text
    assert "&nbsp;" not in message.snippet
    assert "洪智伟 您好" in message.snippet


def test_mock_connector_paginates_and_finishes():
    connector = MockEmailConnector()
    context = AccountContext(account_id="acc", email_address="demo3@company.com")
    folders = connector.list_folders(context)
    assert {folder.role for folder in folders} >= {"inbox", "sent"}
    inbox = FolderInfo(provider_folder_id="INBOX", name="收件箱", role="inbox")
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        page = connector.sync(context, inbox, cursor, limit=3, since_days=90)
        seen.extend(message.provider_message_id for message in page.messages)
        cursor = page.next_cursor
        pages += 1
        if not page.has_more:
            break
    assert pages >= 3
    assert len(seen) == len(set(seen)) == 8
    done_page = connector.sync(context, inbox, cursor, limit=3)
    assert done_page.messages == []


def test_imap_connector_sends_client_id_before_selecting_inbox(monkeypatch):
    class FakeImap:
        def __init__(self):
            self.calls: list[tuple] = []

        def login(self, username, password):
            self.calls.append(("login", username, password))
            return ("OK", [b"Logged in"])

        def xatom(self, name, *args):
            self.calls.append((name.upper(), *args))
            return ("OK", [b"ID completed"])

        def select(self, mailbox="INBOX", readonly=False):
            self.calls.append(("select", mailbox, readonly))
            return ("OK", [b"1"])

        def logout(self):
            self.calls.append(("logout",))

    fake = FakeImap()
    monkeypatch.setattr(
        "app.connectors.email.imap.imaplib.IMAP4_SSL",
        lambda **kwargs: fake,
    )
    connector = ImapConnector(resolve_imap_config("netease_163_personal"))
    context = AccountContext(
        account_id="acc",
        email_address="dave@163.com",
        credentials={"username": "dave@163.com", "password": "auth-code"},
    )
    connector.test_connection(context)
    names = [call[0] for call in fake.calls]
    assert names == ["login", "ID", "select", "logout"]
    assert fake.calls[0] == ("login", "dave@163.com", "auth-code")
    assert fake.calls[1][1].startswith("(")
    assert fake.calls[2] == ("select", "INBOX", True)


def test_imap_profile_resolution_and_overrides():
    config = resolve_imap_config("alibaba", {"imap_host": "custom.example.com"})
    assert config["imap_host"] == "custom.example.com"
    assert config["smtp_host"] == "smtp.qiye.aliyun.com"
    assert resolve_imap_config("qq_personal")["imap_host"] == "imap.qq.com"
    assert resolve_imap_config("netease_163_personal")["imap_host"] == "imap.163.com"
    assert resolve_imap_config("netease_126_personal")["imap_host"] == "imap.126.com"
    gmail = resolve_imap_config("gmail")
    assert gmail["imap_host"] == "imap.gmail.com"
    assert gmail["imap_port"] == 993
    assert gmail["smtp_host"] == "smtp.gmail.com"
    assert gmail["smtp_port"] == 465
    custom = resolve_imap_config(None, {"imap_host": "imap.custom.example.com", "imap_port": 993})
    assert custom["imap_host"] == "imap.custom.example.com"
    assert custom["imap_port"] == 993
    try:
        resolve_imap_config("unknown")
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("unknown profile should raise")


def test_mock_dataset_dates_are_recent():
    connector = MockEmailConnector()
    context = AccountContext(account_id="acc", email_address="mock-demo@company.com")
    folder = FolderInfo(provider_folder_id="INBOX", name="Inbox", role="inbox")
    page = connector.sync(context, folder, None, limit=100, since_days=90)
    assert page.messages
    assert all(
        message.sent_at is not None and message.sent_at >= utc_now() - timedelta(days=90)
        for message in page.messages
    )
