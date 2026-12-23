"""Schemas for multi-turn email chat, memory and referenced email Q&A."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.email import Citation, ModelUsageResponse, SearchScope

ChatKind = Literal["search", "email"]
MemoryKind = Literal["fact", "preference", "instruction"]
MemoryScope = Literal["global", "search", "email"]


class ChatConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    kind: ChatKind = "search"
    scope: SearchScope = "primary"
    account_ids: list[str] = []
    thread_id: str | None = None
    message_id: str | None = None


class ChatConversationUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ChatConversationResponse(BaseModel):
    id: str
    title: str
    kind: str
    scope: str
    account_ids: list[str] = []
    thread_id: str | None = None
    message_id: str | None = None
    message_count: int = 0
    last_message_preview: str = ""
    created_at: datetime
    updated_at: datetime


class ChatFileResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    size_bytes: int
    sha256: str = ""
    source: str = "upload"
    extraction_status: str
    extraction_error: str | None = None
    page_count: int = 0
    text_chars: int = 0
    created_at: datetime
    updated_at: datetime


class ChatFileReference(BaseModel):
    id: str
    filename: str
    mime_type: str = "application/octet-stream"
    size_bytes: int = 0
    source: str = "upload"
    extraction_status: str = "extracted"
    page_count: int = 0
    text_chars: int = 0


class ChatMessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    citations: list[Citation] = []
    referenced_message_ids: list[str] = []
    referenced_messages: list[Citation] = []
    referenced_file_ids: list[str] = []
    referenced_files: list[ChatFileReference] = []
    intent: str | None = None
    tool_calls: list[dict[str, Any]] = []
    model: str | None = None
    usage: ModelUsageResponse | None = None
    created_at: datetime


class ChatConversationDetailResponse(ChatConversationResponse):
    messages: list[ChatMessageResponse] = []


class ChatSendRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    reference_message_ids: list[str] = Field(default_factory=list)
    reference_file_ids: list[str] = Field(default_factory=list)
    scope: SearchScope | None = None
    account_ids: list[str] | None = None
    save_to_long_term_memory: bool = False


class ChatSendResponse(BaseModel):
    conversation: ChatConversationResponse
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    citations: list[Citation] = []
    referenced_messages: list[Citation] = []
    referenced_files: list[ChatFileReference] = []
    context_usage: dict[str, Any] | None = None
    intent: str | None = None
    tool_calls: list[dict[str, Any]] = []
    model: str | None = None
    usage: ModelUsageResponse | None = None


class ChatMemoryCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    kind: MemoryKind = "fact"
    enabled: bool = True
    scope: MemoryScope = "global"
    source_conversation_id: str | None = None


class ChatMemoryUpdateRequest(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    kind: MemoryKind | None = None
    enabled: bool | None = None
    scope: MemoryScope | None = None


class ChatMemoryResponse(BaseModel):
    id: str
    content: str
    kind: str
    enabled: bool = True
    scope: str = "global"
    source_conversation_id: str | None = None
    created_at: datetime
    updated_at: datetime
