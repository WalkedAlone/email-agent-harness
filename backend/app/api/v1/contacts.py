"""Contacts and sender group endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.contacts import (
    ContactCreateRequest,
    ContactGroupCreateRequest,
    ContactGroupMembersRequest,
    ContactGroupResponse,
    ContactGroupUpdateRequest,
    ContactResponse,
    ContactUpdateRequest,
    SaveSenderRequest,
    SaveSenderResponse,
)
from app.services import contact_service

router = APIRouter(prefix="/contacts", tags=["contacts"])
groups_router = APIRouter(prefix="/contact-groups", tags=["contacts"])


@router.get("", response_model=list[ContactResponse])
def list_contacts(
    q: str | None = Query(default=None, max_length=200),
    group_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ContactResponse]:
    contacts = contact_service.list_contacts(db, user, q=q, group_id=group_id)
    return [ContactResponse(**contact_service.serialize_contact(item)) for item in contacts]


@router.post("", response_model=ContactResponse, status_code=201)
def create_contact(
    payload: ContactCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactResponse:
    contact = contact_service.create_contact(db, user, payload)
    return ContactResponse(**contact_service.serialize_contact(contact))


@router.post("/from-message/{message_id}", response_model=SaveSenderResponse)
def save_sender_from_message(
    message_id: str,
    payload: SaveSenderRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SaveSenderResponse:
    group_ids = payload.group_ids if payload is not None else None
    contact, created = contact_service.save_sender_from_message(
        db, user, message_id, group_ids=group_ids
    )
    return SaveSenderResponse(
        contact=ContactResponse(**contact_service.serialize_contact(contact)),
        created=created,
    )


@router.get("/{contact_id}", response_model=ContactResponse)
def get_contact(
    contact_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactResponse:
    contact = contact_service.get_contact_owned(db, user, contact_id)
    return ContactResponse(**contact_service.serialize_contact(contact))


@router.patch("/{contact_id}", response_model=ContactResponse)
def update_contact(
    contact_id: str,
    payload: ContactUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactResponse:
    contact = contact_service.update_contact(db, user, contact_id, payload)
    return ContactResponse(**contact_service.serialize_contact(contact))


@router.delete("/{contact_id}", response_model=MessageResponse)
def delete_contact(
    contact_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    contact_service.delete_contact(db, user, contact_id)
    return MessageResponse(message="Contact deleted.")


@groups_router.get("", response_model=list[ContactGroupResponse])
def list_groups(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ContactGroupResponse]:
    return [
        ContactGroupResponse(**contact_service.serialize_group(item))
        for item in contact_service.list_groups(db, user)
    ]


@groups_router.post("", response_model=ContactGroupResponse, status_code=201)
def create_group(
    payload: ContactGroupCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactGroupResponse:
    group = contact_service.create_group(db, user, payload)
    return ContactGroupResponse(**contact_service.serialize_group(group))


@groups_router.patch("/{group_id}", response_model=ContactGroupResponse)
def update_group(
    group_id: str,
    payload: ContactGroupUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactGroupResponse:
    group = contact_service.update_group(db, user, group_id, payload)
    return ContactGroupResponse(**contact_service.serialize_group(group))


@groups_router.delete("/{group_id}", response_model=MessageResponse)
def delete_group(
    group_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    contact_service.delete_group(db, user, group_id)
    return MessageResponse(message="Contact group deleted.")


@groups_router.post("/{group_id}/members", response_model=ContactGroupResponse)
def add_group_members(
    group_id: str,
    payload: ContactGroupMembersRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ContactGroupResponse:
    group = contact_service.add_group_members(db, user, group_id, payload.contact_ids)
    return ContactGroupResponse(**contact_service.serialize_group(group))


@groups_router.delete("/{group_id}/members/{contact_id}", response_model=MessageResponse)
def remove_group_member(
    group_id: str,
    contact_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    contact_service.remove_group_member(db, user, group_id, contact_id)
    return MessageResponse(message="Contact removed from group.")
