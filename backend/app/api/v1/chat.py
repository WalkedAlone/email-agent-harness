"""Multi-turn email chat and long-term memory endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import (
    ChatConversationCreateRequest,
    ChatConversationDetailResponse,
    ChatConversationResponse,
    ChatConversationUpdateRequest,
    ChatMemoryCreateRequest,
    ChatMemoryResponse,
    ChatMemoryUpdateRequest,
    ChatSendRequest,
    ChatSendResponse,
)
from app.schemas.common import MessageResponse
from app.services import chat_service

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/conversations", response_model=list[ChatConversationResponse])
def list_conversations(
    limit: int = Query(default=50, ge=1, le=200),
    q: str | None = Query(default=None, max_length=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatConversationResponse]:
    return [
        ChatConversationResponse(**item)
        for item in chat_service.list_conversations(db, user, limit=limit, q=q)
    ]


@router.post("/conversations", response_model=ChatConversationResponse, status_code=201)
def create_conversation(
    payload: ChatConversationCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatConversationResponse:
    return ChatConversationResponse(**chat_service.create_conversation(db, user, payload))


@router.get("/conversations/{conversation_id}", response_model=ChatConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatConversationDetailResponse:
    return ChatConversationDetailResponse(
        **chat_service.get_conversation_detail(db, user, conversation_id)
    )


@router.patch("/conversations/{conversation_id}", response_model=ChatConversationResponse)
def update_conversation(
    conversation_id: str,
    payload: ChatConversationUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatConversationResponse:
    return ChatConversationResponse(
        **chat_service.update_conversation(db, user, conversation_id, payload)
    )


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    chat_service.delete_conversation(db, user, conversation_id)
    return MessageResponse(message="Conversation deleted.")


@router.get("/conversations/{conversation_id}/export")
def export_conversation(
    conversation_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    filename, media_type, content = chat_service.export_conversation(
        db, user, conversation_id, fmt=format
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/conversations/{conversation_id}/messages", response_model=ChatSendResponse)
def send_message(
    conversation_id: str,
    payload: ChatSendRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatSendResponse:
    return ChatSendResponse(
        **chat_service.send_message(db, user, conversation_id, payload)
    )


@router.get("/memories", response_model=list[ChatMemoryResponse])
def list_memories(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatMemoryResponse]:
    return [ChatMemoryResponse(**item) for item in chat_service.list_memories(db, user)]


@router.post("/memories", response_model=ChatMemoryResponse, status_code=201)
def create_memory(
    payload: ChatMemoryCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMemoryResponse:
    return ChatMemoryResponse(**chat_service.create_memory(db, user, payload))


@router.patch("/memories/{memory_id}", response_model=ChatMemoryResponse)
def update_memory(
    memory_id: str,
    payload: ChatMemoryUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMemoryResponse:
    return ChatMemoryResponse(**chat_service.update_memory(db, user, memory_id, payload))


@router.delete("/memories/{memory_id}", response_model=MessageResponse)
def delete_memory(
    memory_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    chat_service.delete_memory(db, user, memory_id)
    return MessageResponse(message="Memory deleted.")
