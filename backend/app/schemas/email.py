"""P1 email, inbox, search, AI and usage schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class EmailAccountCreateRequest(BaseModel):
    provider: str = Field(default="mock", max_length=32)
    email_address: EmailStr
    display_name: str = Field(default="", max_length=200)
    color: str = Field(default="", max_length=16)
    account_type: str = Field(default="personal", max_length=32)
    provider_profile: str | None = Field(default=None, max_length=64)
    username: str | None = Field(default=None, max_length=320)
    password: str | None = Field(default=None, max_length=1024)
    imap_host: str | None = Field(default=None, max_length=255)
    imap_port: int | None = Field(default=None, ge=1, le=65535)
    imap_ssl: bool | None = None
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_ssl: bool | None = None
    verify_connection: bool = True


class EmailAccountUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=16)
    sync_enabled: bool | None = None
    is_primary: bool | None = None
    is_default_send: bool | None = None


class EmailAccountResponse(BaseModel):
    id: str
    provider: str
    account_type: str
    email_address: str
    display_name: str
    color: str
    auth_type: str
    status: str
    capabilities: dict[str, Any] = {}
    scopes: list[str] = []
    sync_enabled: bool
    is_primary: bool
    is_default_send: bool
    provider_config: dict[str, Any] = {}
    last_sync_at: datetime | None = None
    sync_error: str | None = None
    created_at: datetime


class GmailCallbackRequest(BaseModel):
    code: str
    state: str


class GmailOAuthStartResponse(BaseModel):
    auth_url: str
    state: str


class GmailWatchResponse(BaseModel):
    account_id: str
    topic: str
    history_id: str
    expiration: str


class FolderResponse(BaseModel):
    id: str
    account_id: str
    provider_folder_id: str
    name: str
    role: str
    unread_count: int
    is_selectable: bool


class AttachmentResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    size_bytes: int
    scan_status: str
    extraction_status: str
    page_count: int = 0
    extracted_text: str | None = None
    extraction_error: str | None = None


class MessageSummaryResponse(BaseModel):
    id: str
    account_id: str
    account_email: str | None = None
    thread_id: str | None = None
    folder_id: str | None = None
    provider_message_id: str
    from_address: str
    from_name: str
    to_addresses: list[str] = []
    subject: str
    snippet: str
    sent_at: datetime | None = None
    is_read: bool
    is_important: bool
    has_attachments: bool
    labels: list[str] = []
    triage_category: str | None = None
    triage_reason: str | None = None
    triage_confidence: float | None = None
    created_at: datetime


class MessageDetailResponse(MessageSummaryResponse):
    cc_addresses: list[str] = []
    bcc_addresses: list[str] = []
    body_text: str = ""
    body_html: str = ""
    rfc_message_id: str | None = None
    in_reply_to: str | None = None
    references: list[str] = []
    flags: list[str] = []
    attachments: list[AttachmentResponse] = []


class ThreadItemResponse(BaseModel):
    id: str
    account_id: str
    account_email: str | None = None
    provider_thread_id: str
    subject: str
    message_count: int
    unread_count: int = 0
    has_attachments: bool = False
    last_message_at: datetime | None = None
    summary: str | None = None
    summary_updated_at: datetime | None = None
    latest_message: MessageSummaryResponse | None = None


class ThreadDetailResponse(BaseModel):
    id: str
    account_id: str
    account_email: str | None = None
    provider_thread_id: str
    subject: str
    message_count: int
    last_message_at: datetime | None = None
    summary: str | None = None
    summary_updated_at: datetime | None = None
    messages: list[MessageDetailResponse] = []


class SyncRequest(BaseModel):
    since_days: int | None = Field(default=None, ge=1, le=3650)
    limit: int | None = Field(default=None, ge=1, le=500)


class SyncResponse(BaseModel):
    account_id: str
    folders_synced: int
    messages_created: int
    messages_updated: int
    threads_created: int
    attachments_created: int
    attachments_extracted: int = 0
    vectors_indexed: int = 0
    auto_triaged: int = 0
    auto_summarized: int = 0
    tasks_created: int = 0
    events_created: int = 0
    notifications_created: int = 0
    status: str
    last_sync_at: datetime | None = None


SearchScope = Literal["primary", "selected", "all"]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    scope: SearchScope = "primary"
    account_ids: list[str] = []
    date_from: datetime | None = None
    date_to: datetime | None = None
    folder_role: str | None = None
    unread: bool | None = None
    has_attachments: bool | None = None
    limit: int = Field(default=20, ge=1, le=100)


class SearchResultItem(BaseModel):
    message_id: str
    thread_id: str | None = None
    account_id: str
    account_email: str | None = None
    subject: str
    from_address: str
    sent_at: datetime | None = None
    snippet: str
    score: float
    citation: str


class SearchResponse(BaseModel):
    query: str
    scope: str
    results: list[SearchResultItem] = []
    total: int


class SearchHistoryItem(BaseModel):
    id: str
    query: str
    kind: str = "search"
    scope: str = "primary"
    account_ids: list[str] = []
    result_count: int = 0
    meta: dict[str, Any] = {}
    created_at: datetime


class Citation(BaseModel):
    message_id: str
    thread_id: str | None = None
    account_id: str
    subject: str
    from_address: str
    sent_at: datetime | None = None
    snippet: str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    scope: SearchScope = "primary"
    account_ids: list[str] = []
    date_from: datetime | None = None
    date_to: datetime | None = None
    limit: int = Field(default=6, ge=1, le=10)


class ModelUsageResponse(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0
    context_usage: dict[str, Any] | None = None


class AskResponse(BaseModel):
    question: str
    answer: str
    citations: list[Citation] = []
    model: str | None = None
    usage: ModelUsageResponse | None = None


class TriageResponse(BaseModel):
    message_id: str
    category: str
    reason: str
    confidence: float | None = None
    model: str | None = None
    usage: ModelUsageResponse | None = None


class TriageFeedbackRequest(BaseModel):
    category: Literal["urgent", "normal", "ignore"]
    reason: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=1000)
    save_as_example: bool = True
    scope: Literal["user", "team"] = "user"


class TriageExampleResponse(BaseModel):
    id: str
    scope: str
    subject: str
    body_excerpt: str
    model_category: str | None = None
    category: str
    reason: str
    note: str = ""
    enabled: bool = True
    message_id: str | None = None
    created_at: datetime
    updated_at: datetime


class TriageFeedbackResponse(BaseModel):
    message_id: str
    category: str
    reason: str
    confidence: float | None = None
    example: TriageExampleResponse | None = None


class ThreadSummaryResponse(BaseModel):
    thread_id: str
    summary: str
    model: str | None = None
    usage: ModelUsageResponse | None = None
    updated_at: datetime | None = None


class ThreadReadResponse(BaseModel):
    thread_id: str
    marked_read: int = 0
    unread_count: int = 0


class DigestRequest(BaseModel):
    day: date | None = None
    scope: SearchScope = "primary"
    account_ids: list[str] = []


class DigestResponse(BaseModel):
    date: date
    digest: str
    message_count: int
    model: str | None = None
    usage: ModelUsageResponse | None = None


class UsageResponse(BaseModel):
    month: str
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    total_tokens: int
    calls: int
    cost_usd: float
    ocr_pages: int = 0
    input_token_limit: int
    output_token_limit: int
    input_quota_level: str = "ok"
    output_quota_level: str = "ok"
    by_task: list[dict[str, Any]] = []
    by_model: list[dict[str, Any]] = []
    by_source: list[dict[str, Any]] = []


class EmailProviderInfo(BaseModel):
    provider: str
    display_name: str
    auth_type: str
    profiles: list[dict[str, Any]] = []
    configured: bool = True
