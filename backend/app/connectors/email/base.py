"""Unified email connector interface and data transfer objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


class ConnectorError(Exception):
    """Base connector exception with a stable error code."""

    code = "connector_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


class AuthExpiredError(ConnectorError):
    code = "auth_expired"


class RateLimitedError(ConnectorError):
    code = "rate_limited"

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class TransientError(ConnectorError):
    code = "transient_error"


class PermanentError(ConnectorError):
    code = "permanent_error"


class UnsupportedCapabilityError(ConnectorError):
    code = "unsupported_capability"


@dataclass
class AccountContext:
    account_id: str
    email_address: str
    credentials: dict[str, Any] = field(default_factory=dict)
    config: dict[str, Any] = field(default_factory=dict)
    capabilities: dict[str, Any] = field(default_factory=dict)


@dataclass
class FolderInfo:
    provider_folder_id: str
    name: str
    role: str = "other"
    unread_count: int = 0
    is_selectable: bool = True


@dataclass
class AttachmentInfo:
    provider_attachment_id: str | None = None
    filename: str = ""
    mime_type: str = "application/octet-stream"
    size_bytes: int = 0
    sha256: str | None = None
    object_key: str | None = None
    content: bytes | None = None


@dataclass
class OutgoingMessage:
    to_addresses: list[str] = field(default_factory=list)
    cc_addresses: list[str] = field(default_factory=list)
    bcc_addresses: list[str] = field(default_factory=list)
    subject: str = ""
    body_text: str = ""
    body_html: str = ""
    in_reply_to: str | None = None
    references: list[str] = field(default_factory=list)
    attachments: list[AttachmentInfo] = field(default_factory=list)


@dataclass
class SendResult:
    provider_message_id: str
    raw_response: str = ""


@dataclass
class RawMessage:
    provider_message_id: str
    provider_thread_id: str
    from_address: str = ""
    from_name: str = ""
    to_addresses: list[str] = field(default_factory=list)
    cc_addresses: list[str] = field(default_factory=list)
    bcc_addresses: list[str] = field(default_factory=list)
    subject: str = ""
    body_text: str = ""
    body_html: str = ""
    snippet: str = ""
    sent_at: datetime | None = None
    received_at: datetime | None = None
    rfc_message_id: str | None = None
    in_reply_to: str | None = None
    references: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    is_read: bool = False
    is_important: bool = False
    attachments: list[AttachmentInfo] = field(default_factory=list)
    raw_object_key: str | None = None


@dataclass
class SyncPage:
    messages: list[RawMessage]
    next_cursor: str | None = None
    has_more: bool = False
    uid_validity: str | None = None


class EmailConnector(Protocol):
    provider: str

    def capabilities(self) -> dict[str, Any]: ...

    def test_connection(self, context: AccountContext) -> None: ...

    def list_folders(self, context: AccountContext) -> list[FolderInfo]: ...

    def sync(
        self,
        context: AccountContext,
        folder: FolderInfo,
        cursor: str | None,
        *,
        limit: int = 100,
        since_days: int = 90,
        uid_validity: str | None = None,
    ) -> SyncPage: ...

    def fetch_message(
        self, context: AccountContext, folder: FolderInfo, provider_message_id: str
    ) -> RawMessage | None: ...

    def send(self, context: AccountContext, message: OutgoingMessage) -> SendResult: ...
