"""Address book contacts, sender groups and sender capture helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.contact import ContactGroup, ContactGroupMember, EmailContact
from app.models.user import User
from app.schemas.contacts import (
    ContactCreateRequest,
    ContactGroupCreateRequest,
    ContactGroupUpdateRequest,
    ContactUpdateRequest,
)
from app.services import email_query_service
from app.services.audit_service import record_audit


def _normalize_email(value: str) -> str:
    email = str(value or "").strip().lower()
    if not email or "@" not in email or " " in email:
        raise AppError("invalid_email_address", "Invalid email address.", status_code=400)
    return email


def _normalize_text(value: str | None, limit: int) -> str:
    return " ".join(str(value or "").strip().split())[:limit]


def serialize_group(group: ContactGroup) -> dict[str, Any]:
    return {
        "id": group.id,
        "name": group.name,
        "description": group.description or "",
        "member_count": len(group.member_links or []),
        "created_at": group.created_at,
        "updated_at": group.updated_at,
    }


def serialize_contact(contact: EmailContact) -> dict[str, Any]:
    groups: list[dict[str, str]] = []
    seen: set[str] = set()
    for link in contact.group_links or []:
        group = link.group
        if group is not None and group.id not in seen:
            seen.add(group.id)
            groups.append({"id": group.id, "name": group.name})
    groups.sort(key=lambda item: item["name"].lower())
    return {
        "id": contact.id,
        "email_address": contact.email_address,
        "display_name": contact.display_name or "",
        "note": contact.note or "",
        "source": contact.source or "manual",
        "groups": groups,
        "created_at": contact.created_at,
        "updated_at": contact.updated_at,
    }


def get_contact_owned(db: Session, user: User, contact_id: str) -> EmailContact:
    contact = db.get(EmailContact, contact_id)
    if contact is None or contact.user_id != user.id:
        raise NotFoundError("Contact not found.", code="contact_not_found")
    return contact


def find_contact_by_email(db: Session, user: User, email_address: str) -> EmailContact | None:
    email = _normalize_email(email_address)
    return db.scalar(
        select(EmailContact).where(
            EmailContact.user_id == user.id,
            EmailContact.email_address == email,
        )
    )


def list_contacts(
    db: Session,
    user: User,
    *,
    q: str | None = None,
    group_id: str | None = None,
) -> list[EmailContact]:
    stmt = select(EmailContact).where(EmailContact.user_id == user.id)
    if group_id:
        get_group_owned(db, user, group_id)
        stmt = stmt.join(
            ContactGroupMember,
            ContactGroupMember.contact_id == EmailContact.id,
        ).where(ContactGroupMember.group_id == group_id)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            EmailContact.email_address.ilike(needle)
            | EmailContact.display_name.ilike(needle)
            | EmailContact.note.ilike(needle)
        )
    stmt = stmt.order_by(
        EmailContact.display_name.asc(),
        EmailContact.email_address.asc(),
    )
    return list(db.scalars(stmt).unique().all())


def _get_groups_owned(db: Session, user: User, group_ids: list[str]) -> list[ContactGroup]:
    ids = list(dict.fromkeys(item for item in group_ids if item))
    if not ids:
        return []
    groups = list(
        db.scalars(
            select(ContactGroup).where(
                ContactGroup.user_id == user.id,
                ContactGroup.id.in_(ids),
            )
        ).all()
    )
    if len(groups) != len(ids):
        raise NotFoundError("Contact group not found.", code="contact_group_not_found")
    return groups


def _set_contact_groups(
    db: Session, user: User, contact: EmailContact, group_ids: list[str]
) -> None:
    groups = _get_groups_owned(db, user, group_ids)
    desired = {group.id for group in groups}
    existing = {link.group_id for link in contact.group_links or []}
    for link in list(contact.group_links or []):
        if link.group_id not in desired:
            contact.group_links.remove(link)
    for group in groups:
        if group.id not in existing:
            contact.group_links.append(ContactGroupMember(group_id=group.id))


def create_contact(db: Session, user: User, payload: ContactCreateRequest) -> EmailContact:
    email = _normalize_email(str(payload.email_address))
    existing = find_contact_by_email(db, user, email)
    if existing is not None:
        raise ConflictError("Contact already exists.", code="contact_exists")
    contact = EmailContact(
        user_id=user.id,
        email_address=email,
        display_name=_normalize_text(payload.display_name, 255),
        note=_normalize_text(payload.note, 2000),
        source="manual",
    )
    db.add(contact)
    db.flush()
    _set_contact_groups(db, user, contact, payload.group_ids)
    record_audit(
        db,
        "contact.created",
        actor=user,
        resource_type="email_contact",
        resource_id=contact.id,
        details={"email": email},
    )
    db.commit()
    db.refresh(contact)
    serialize_contact(contact)
    return contact


def update_contact(
    db: Session, user: User, contact_id: str, payload: ContactUpdateRequest
) -> EmailContact:
    contact = get_contact_owned(db, user, contact_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("display_name") is not None:
        contact.display_name = _normalize_text(changes["display_name"], 255)
    if changes.get("note") is not None:
        contact.note = _normalize_text(changes["note"], 2000)
    if changes.get("group_ids") is not None:
        _set_contact_groups(db, user, contact, changes["group_ids"])
    record_audit(
        db,
        "contact.updated",
        actor=user,
        resource_type="email_contact",
        resource_id=contact.id,
        details={"email": contact.email_address},
    )
    db.commit()
    db.refresh(contact)
    serialize_contact(contact)
    return contact


def delete_contact(db: Session, user: User, contact_id: str) -> None:
    contact = get_contact_owned(db, user, contact_id)
    email = contact.email_address
    db.delete(contact)
    record_audit(
        db,
        "contact.deleted",
        actor=user,
        resource_type="email_contact",
        resource_id=contact_id,
        details={"email": email},
    )
    db.commit()


def save_sender_from_message(
    db: Session,
    user: User,
    message_id: str,
    *,
    group_ids: list[str] | None = None,
) -> tuple[EmailContact, bool]:
    message, _account = email_query_service.get_message_owned(db, user, message_id)
    email = _normalize_email(message.from_address or "")
    display_name = _normalize_text(message.from_name, 255) or email
    existing = find_contact_by_email(db, user, email)
    if existing is not None:
        if not existing.display_name and display_name:
            existing.display_name = display_name
        if group_ids is not None:
            _set_contact_groups(db, user, existing, group_ids)
        db.commit()
        db.refresh(existing)
        serialize_contact(existing)
        return existing, False
    contact = EmailContact(
        user_id=user.id,
        email_address=email,
        display_name=display_name,
        note="保存自邮件发件人",
        source="received",
    )
    db.add(contact)
    db.flush()
    if group_ids:
        _set_contact_groups(db, user, contact, group_ids)
    record_audit(
        db,
        "contact.saved_from_message",
        actor=user,
        resource_type="email_contact",
        resource_id=contact.id,
        details={"email": email, "message_id": message_id},
    )
    db.commit()
    db.refresh(contact)
    serialize_contact(contact)
    return contact, True


def get_group_owned(db: Session, user: User, group_id: str) -> ContactGroup:
    group = db.get(ContactGroup, group_id)
    if group is None or group.user_id != user.id:
        raise NotFoundError("Contact group not found.", code="contact_group_not_found")
    return group


def list_groups(db: Session, user: User) -> list[ContactGroup]:
    return list(
        db.scalars(
            select(ContactGroup)
            .where(ContactGroup.user_id == user.id)
            .order_by(ContactGroup.name.asc())
        ).all()
    )


def create_group(db: Session, user: User, payload: ContactGroupCreateRequest) -> ContactGroup:
    name = _normalize_text(payload.name, 120)
    if not name:
        raise AppError("group_name_required", "Group name is required.", status_code=400)
    duplicate = db.scalar(
        select(ContactGroup).where(
            ContactGroup.user_id == user.id,
            func.lower(ContactGroup.name) == name.lower(),
        )
    )
    if duplicate is not None:
        raise ConflictError("Contact group name already exists.", code="contact_group_exists")
    group = ContactGroup(
        user_id=user.id,
        name=name,
        description=_normalize_text(payload.description, 2000),
    )
    db.add(group)
    record_audit(
        db,
        "contact_group.created",
        actor=user,
        resource_type="contact_group",
        resource_id=group.id,
        details={"name": name},
    )
    db.commit()
    db.refresh(group)
    return group


def update_group(
    db: Session, user: User, group_id: str, payload: ContactGroupUpdateRequest
) -> ContactGroup:
    group = get_group_owned(db, user, group_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("name") is not None:
        name = _normalize_text(changes["name"], 120)
        if not name:
            raise AppError("group_name_required", "Group name is required.", status_code=400)
        duplicate = db.scalar(
            select(ContactGroup).where(
                ContactGroup.user_id == user.id,
                func.lower(ContactGroup.name) == name.lower(),
                ContactGroup.id != group.id,
            )
        )
        if duplicate is not None:
            raise ConflictError("Contact group name already exists.", code="contact_group_exists")
        group.name = name
    if changes.get("description") is not None:
        group.description = _normalize_text(changes["description"], 2000)
    record_audit(
        db,
        "contact_group.updated",
        actor=user,
        resource_type="contact_group",
        resource_id=group.id,
        details={"name": group.name},
    )
    db.commit()
    db.refresh(group)
    return group


def delete_group(db: Session, user: User, group_id: str) -> None:
    group = get_group_owned(db, user, group_id)
    name = group.name
    db.delete(group)
    record_audit(
        db,
        "contact_group.deleted",
        actor=user,
        resource_type="contact_group",
        resource_id=group_id,
        details={"name": name},
    )
    db.commit()


def add_group_members(
    db: Session, user: User, group_id: str, contact_ids: list[str]
) -> ContactGroup:
    group = get_group_owned(db, user, group_id)
    ids = list(dict.fromkeys(item for item in contact_ids if item))
    contacts = list(
        db.scalars(
            select(EmailContact).where(
                EmailContact.user_id == user.id,
                EmailContact.id.in_(ids),
            )
        ).all()
    )
    if len(contacts) != len(ids):
        raise NotFoundError("Contact not found.", code="contact_not_found")
    existing = {link.contact_id for link in group.member_links or []}
    for contact in contacts:
        if contact.id not in existing:
            group.member_links.append(ContactGroupMember(contact_id=contact.id))
    db.commit()
    db.refresh(group)
    return group


def remove_group_member(db: Session, user: User, group_id: str, contact_id: str) -> None:
    group = get_group_owned(db, user, group_id)
    target = next(
        (link for link in group.member_links or [] if link.contact_id == contact_id),
        None,
    )
    if target is None:
        raise NotFoundError("Group member not found.", code="contact_group_member_not_found")
    group.member_links.remove(target)
    db.commit()


def addresses_for_groups(db: Session, user: User, group_ids: list[str]) -> list[str]:
    groups = _get_groups_owned(db, user, group_ids)
    addresses: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for link in group.member_links or []:
            contact = link.contact
            if contact is not None and contact.email_address not in seen:
                seen.add(contact.email_address)
                addresses.append(contact.email_address)
    return addresses
