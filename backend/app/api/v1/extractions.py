"""Task/event extraction, confirmation and iCal export endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.p2 import (
    ExtractedEventResponse,
    ExtractedTaskResponse,
    ExtractionListResponse,
    ExtractionUpdateRequest,
    ReminderListResponse,
)
from app.services import extraction_service

router = APIRouter(tags=["extractions"])


@router.get("/extractions", response_model=ExtractionListResponse)
def list_extractions(
    status: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractionListResponse:
    data = extraction_service.list_extractions(db, user, status=status)
    return ExtractionListResponse(
        tasks=[extraction_service.serialize_task(item) for item in data["tasks"]],
        events=[extraction_service.serialize_event(item) for item in data["events"]],
    )


@router.get("/extractions/reminders", response_model=ReminderListResponse)
def list_reminders(
    within_hours: int = Query(default=48, ge=1, le=720),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReminderListResponse:
    return ReminderListResponse(
        **extraction_service.list_due_reminders(db, user, within_hours=within_hours)
    )


@router.get("/extractions/deleted", response_model=ExtractionListResponse)
def list_deleted_extractions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractionListResponse:
    data = extraction_service.list_deleted_extractions(db, user)
    return ExtractionListResponse(
        tasks=[extraction_service.serialize_task(item) for item in data["tasks"]],
        events=[extraction_service.serialize_event(item) for item in data["events"]],
    )


@router.post("/email/messages/{message_id}/extract", response_model=ExtractionListResponse)
def extract_message(
    message_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractionListResponse:
    data = extraction_service.extract_message(db, user, message_id)
    return ExtractionListResponse(
        tasks=[extraction_service.serialize_task(item) for item in data["tasks"]],
        events=[extraction_service.serialize_event(item) for item in data["events"]],
    )


@router.patch("/extractions/tasks/{task_id}", response_model=ExtractedTaskResponse)
def update_task(
    task_id: str,
    payload: ExtractionUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractedTaskResponse:
    task = extraction_service.update_task(db, user, task_id, payload)
    return ExtractedTaskResponse(**extraction_service.serialize_task(task))


@router.patch("/extractions/events/{event_id}", response_model=ExtractedEventResponse)
def update_event(
    event_id: str,
    payload: ExtractionUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractedEventResponse:
    event = extraction_service.update_event(db, user, event_id, payload)
    return ExtractedEventResponse(**extraction_service.serialize_event(event))


@router.delete("/extractions/tasks/{task_id}", response_model=MessageResponse)
def delete_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    extraction_service.delete_task(db, user, task_id)
    return MessageResponse(message="Extracted task moved to recently deleted.")


@router.post("/extractions/tasks/{task_id}/restore", response_model=ExtractedTaskResponse)
def restore_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractedTaskResponse:
    task = extraction_service.restore_task(db, user, task_id)
    return ExtractedTaskResponse(**extraction_service.serialize_task(task))


@router.delete("/extractions/tasks/{task_id}/purge", response_model=MessageResponse)
def purge_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    extraction_service.purge_task(db, user, task_id)
    return MessageResponse(message="Extracted task permanently deleted.")


@router.delete("/extractions/events/{event_id}", response_model=MessageResponse)
def delete_event(
    event_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    extraction_service.delete_event(db, user, event_id)
    return MessageResponse(message="Extracted event moved to recently deleted.")


@router.post("/extractions/events/{event_id}/restore", response_model=ExtractedEventResponse)
def restore_event(
    event_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExtractedEventResponse:
    event = extraction_service.restore_event(db, user, event_id)
    return ExtractedEventResponse(**extraction_service.serialize_event(event))


@router.delete("/extractions/events/{event_id}/purge", response_model=MessageResponse)
def purge_event(
    event_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    extraction_service.purge_event(db, user, event_id)
    return MessageResponse(message="Extracted event permanently deleted.")


@router.get("/extractions/export.ics")
def export_ical(
    status: str = Query(default="confirmed"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    content = extraction_service.export_ical(db, user, status=status)
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="harness-extractions.ics"'},
    )
