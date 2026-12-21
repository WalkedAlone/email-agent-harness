"""P2 request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

DraftMode = Literal["new", "reply", "reply_all", "forward"]
DraftSendMode = Literal["single", "individual"]


class DraftCreateRequest(BaseModel):
    account_id: str | None = None
    mode: DraftMode = "new"
    send_mode: DraftSendMode = "single"
    source_message_id: str | None = None
    to: list[EmailStr] = []
    cc: list[EmailStr] = []
    bcc: list[EmailStr] = []
    subject: str = Field(default="", max_length=1000)
    body_text: str = ""
    body_html: str = ""
    generate_with_ai: bool = False
    tone: str = Field(default="professional", max_length=64)
    length: str = Field(default="medium", max_length=32)
    instructions: str = Field(default="", max_length=1000)


class DraftUpdateRequest(BaseModel):
    send_mode: DraftSendMode | None = None
    to: list[EmailStr] | None = None
    cc: list[EmailStr] | None = None
    bcc: list[EmailStr] | None = None
    subject: str | None = Field(default=None, max_length=1000)
    body_text: str | None = None
    body_html: str | None = None


class DraftAttachmentResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    size_bytes: int
    sha256: str = ""
    created_at: datetime


class DraftResponse(BaseModel):
    id: str
    account_id: str
    thread_id: str | None = None
    source_message_id: str | None = None
    mode: str
    send_mode: str = "single"
    to_addresses: list[str] = []
    cc_addresses: list[str] = []
    bcc_addresses: list[str] = []
    subject: str
    body_text: str
    body_html: str = ""
    status: str
    generated_by_ai: bool = False
    model: str | None = None
    attachments: list[DraftAttachmentResponse] = []
    created_at: datetime
    updated_at: datetime


class DraftSubmitRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, max_length=128)
    confirm_warnings: bool = True


class OutboxResponse(BaseModel):
    id: str
    draft_id: str | None = None
    message_id: str | None = None
    thread_id: str | None = None
    account_id: str
    recipient_address: str | None = None
    idempotency_key: str
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None = None
    warnings: list[str] = []
    sent_at: datetime | None = None
    provider_message_id: str | None = None
    created_at: datetime
    updated_at: datetime


class DraftSubmitResponse(BaseModel):
    draft: DraftResponse
    outbox: OutboxResponse
    outbox_items: list[OutboxResponse] = []
    warnings: list[str] = []


class RuleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    trigger: str = Field(default="message_received", max_length=64)
    conditions: dict[str, Any] = {}
    actions: list[dict[str, Any]] = []


class RuleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    conditions: dict[str, Any] | None = None
    actions: list[dict[str, Any]] | None = None


class RuleResponse(BaseModel):
    id: str
    name: str
    description: str
    trigger: str
    conditions: dict[str, Any] = {}
    actions: list[dict[str, Any]] = []
    enabled: bool
    status: str
    approved_by: str | None = None
    approved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RulePreviewRequest(BaseModel):
    message_id: str


class RulePreviewResponse(BaseModel):
    rule_id: str
    message_id: str
    matched: bool
    conditions_result: dict[str, Any] = {}
    actions: list[dict[str, Any]] = []


class RuleDecisionRequest(BaseModel):
    approve: bool = True


class RuleRunResponse(BaseModel):
    id: str
    rule_id: str
    message_id: str | None = None
    matched: bool
    status: str
    actions: list[dict[str, Any]] = []
    error: str | None = None
    created_at: datetime


class NotificationResponse(BaseModel):
    id: str
    title: str
    body: str
    resource_type: str | None = None
    resource_id: str | None = None
    read_at: datetime | None = None
    created_at: datetime


class AttachmentExtractionResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    size_bytes: int
    scan_status: str
    extraction_status: str
    page_count: int = 0
    extracted_text: str | None = None
    extraction_error: str | None = None


class ExtractedTaskResponse(BaseModel):
    id: str
    message_id: str | None = None
    account_id: str | None = None
    title: str
    description: str
    assignee: str | None = None
    due_at: datetime | None = None
    confidence: float | None = None
    status: str
    source: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


class ExtractedEventResponse(BaseModel):
    id: str
    message_id: str | None = None
    account_id: str | None = None
    title: str
    description: str
    start_at: datetime | None = None
    end_at: datetime | None = None
    location: str | None = None
    attendees: list[str] = []
    meeting_url: str | None = None
    google_calendar_url: str | None = None
    confidence: float | None = None
    status: str
    source: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None


class ReminderItemResponse(BaseModel):
    kind: str
    id: str
    title: str
    description: str = ""
    when: datetime | None = None
    urgency: str
    hours_until: float | None = None
    message_id: str | None = None
    account_id: str | None = None
    google_calendar_url: str | None = None


class ReminderListResponse(BaseModel):
    within_hours: int
    overdue: int = 0
    due_soon: int = 0
    items: list[ReminderItemResponse] = []


class ExtractionListResponse(BaseModel):
    tasks: list[ExtractedTaskResponse] = []
    events: list[ExtractedEventResponse] = []


class ExtractionUpdateRequest(BaseModel):
    status: Literal["candidate", "confirmed", "completed", "dismissed"]
    title: str | None = Field(default=None, max_length=500)
    description: str | None = None
    due_at: datetime | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    location: str | None = Field(default=None, max_length=500)


class ModelCredentialCreateRequest(BaseModel):
    provider: str = Field(min_length=1, max_length=32)
    api_key: str = Field(min_length=1, max_length=4096)
    label: str = Field(default="", max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    model_allowlist: list[str] = []


class ModelCredentialResponse(BaseModel):
    id: str
    provider: str
    provider_display_name: str
    label: str
    base_url: str
    api_key_masked: str
    model_allowlist: list[str] = []
    enabled: bool
    created_at: datetime
    updated_at: datetime


class ModelPreferenceUpdateRequest(BaseModel):
    use_byok: bool | None = None
    preferred_credential_id: str | None = None
    preferred_model: str | None = Field(default=None, max_length=128)


class ModelPolicyUpdateRequest(BaseModel):
    allow_external_models: bool | None = None
    byok_enabled: bool | None = None
    pii_masking_enabled: bool | None = None
    allow_attachment_full_text: bool | None = None
    allowed_byok_providers: list[str] | None = None
    company_model: str | None = None
