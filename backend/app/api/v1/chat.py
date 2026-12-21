"""Multi-turn email chat and long-term memory endpoints."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import (
    ChatConversationCreateRequest,
    ChatConversationDetailResponse,
    ChatConversationResponse,
    ChatConversationUpdateRequest,
    ChatFileResponse,
    ChatMemoryCreateRequest,
    ChatMemoryResponse,
    ChatMemoryUpdateRequest,
    ChatSendRequest,
    ChatSendResponse,
)
from app.schemas.common import MessageResponse
from app.services import chat_file_service, chat_service

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/files", response_model=list[ChatFileResponse])
def list_chat_files(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatFileResponse]:
    return [
        ChatFileResponse(**chat_file_service.serialize_chat_file(item))
        for item in chat_file_service.list_chat_files(db, user, q=q, limit=limit)
    ]


@router.post("/files", response_model=ChatFileResponse, status_code=201)
async def upload_chat_file(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatFileResponse:
    settings = get_settings()
    content = await file.read(settings.max_attachment_bytes + 1)
    try:
        stored = chat_file_service.create_chat_file(
            db,
            user,
            filename=file.filename,
            content_type=file.content_type,
            content=content,
            source="upload",
        )
    finally:
        await file.close()
    return ChatFileResponse(**chat_file_service.serialize_chat_file(stored))


@router.get("/files/{file_id}/download")
def download_chat_file(
    file_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    file, content = chat_file_service.get_chat_file_download(db, user, file_id)
    filename = quote(file.filename or "file")
    return Response(
        content=content,
        media_type=file.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Content-Length": str(len(content)),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/files/{file_id}", response_model=MessageResponse)
def delete_chat_file(
    file_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    chat_file_service.delete_chat_file(db, user, file_id)
    return MessageResponse(message="File deleted.")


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
