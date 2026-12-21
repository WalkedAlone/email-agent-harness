"""API v1 aggregate router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    analytics,
    attachments,
    auth,
    chat,
    contacts,
    drafts,
    email,
    extractions,
    governance,
    models,
    p2_admin,
    rules,
    usage,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(email.router)
api_router.include_router(contacts.router)
api_router.include_router(contacts.groups_router)
api_router.include_router(drafts.router)
api_router.include_router(attachments.router)
api_router.include_router(extractions.router)
api_router.include_router(chat.router)
api_router.include_router(analytics.router)
api_router.include_router(rules.router)
api_router.include_router(rules.notifications_router)
api_router.include_router(models.router)
api_router.include_router(usage.router)
api_router.include_router(governance.router)
api_router.include_router(admin.router)
api_router.include_router(p2_admin.router)
api_router.include_router(governance.admin_router)
