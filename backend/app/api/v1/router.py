"""API v1 aggregate router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import admin, auth

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(admin.router)
