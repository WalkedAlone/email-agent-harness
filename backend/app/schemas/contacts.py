"""Contact and sender group schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class ContactGroupBrief(BaseModel):
    id: str
    name: str


class ContactGroupResponse(BaseModel):
    id: str
    name: str
    description: str = ""
    member_count: int = 0
    created_at: datetime
    updated_at: datetime


class ContactResponse(BaseModel):
    id: str
    email_address: str
    display_name: str = ""
    note: str = ""
    source: str = "manual"
    groups: list[ContactGroupBrief] = []
    created_at: datetime
    updated_at: datetime


class ContactCreateRequest(BaseModel):
    email_address: EmailStr
    display_name: str = Field(default="", max_length=255)
    note: str = Field(default="", max_length=2000)
    group_ids: list[str] = []


class ContactUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=2000)
    group_ids: list[str] | None = None


class ContactGroupCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class ContactGroupUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class ContactGroupMembersRequest(BaseModel):
    contact_ids: list[str] = []


class SaveSenderRequest(BaseModel):
    group_ids: list[str] | None = None


class SaveSenderResponse(BaseModel):
    contact: ContactResponse
    created: bool
