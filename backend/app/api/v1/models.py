"""Employee model credentials and preferences endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.p2 import (
    ModelCredentialCreateRequest,
    ModelCredentialResponse,
    ModelPreferenceUpdateRequest,
)
from app.services import model_credential_service

router = APIRouter(tags=["models"])


@router.get("/models")
def list_models(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return model_credential_service.available_models(db, user)


@router.get("/me/model-credentials", response_model=list[ModelCredentialResponse])
def list_model_credentials(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ModelCredentialResponse]:
    return [
        ModelCredentialResponse(**model_credential_service.serialize_credential(item))
        for item in model_credential_service.list_credentials(db, user)
    ]


@router.post(
    "/me/model-credentials", response_model=ModelCredentialResponse, status_code=201
)
def create_model_credential(
    payload: ModelCredentialCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ModelCredentialResponse:
    credential = model_credential_service.create_credential(
        db,
        user,
        provider=payload.provider,
        api_key=payload.api_key,
        label=payload.label,
        base_url=payload.base_url,
        model_allowlist=payload.model_allowlist,
    )
    return ModelCredentialResponse(
        **model_credential_service.serialize_credential(credential)
    )


@router.delete("/me/model-credentials/{credential_id}", response_model=MessageResponse)
def delete_model_credential(
    credential_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    model_credential_service.delete_credential(db, user, credential_id)
    return MessageResponse(message="Model credential deleted.")


@router.patch("/me/model-preferences")
def update_model_preference(
    payload: ModelPreferenceUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    setting = model_credential_service.update_preference(
        db,
        user,
        use_byok=payload.use_byok,
        preferred_credential_id=payload.preferred_credential_id,
        preferred_model=payload.preferred_model,
    )
    return {
        "preference": model_credential_service.serialize_setting(setting),
        "models": model_credential_service.available_models(db, user)["models"],
    }
