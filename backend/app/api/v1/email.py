"""P1 email accounts, unified inbox, search and read-only AI endpoints."""

from __future__ import annotations

import base64
import json
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.connectors.email import profiles as email_profiles
from app.connectors.email.gmail import (
    build_gmail_auth_url,
    exchange_gmail_code,
    fetch_gmail_profile,
)
from app.core.config import get_settings
from app.core.exceptions import AppError, AuthenticationError
from app.core.security import create_jwt, decode_jwt
from app.db.session import get_db
from app.models.email import EmailAccount
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.email import (
    AskRequest,
    AskResponse,
    DigestRequest,
    DigestResponse,
    EmailAccountCreateRequest,
    EmailAccountResponse,
    EmailAccountUpdateRequest,
    EmailProviderInfo,
    FolderResponse,
    GmailCallbackRequest,
    GmailOAuthStartResponse,
    GmailWatchResponse,
    MessageSummaryResponse,
    SearchHistoryItem,
    SearchRequest,
    SearchResponse,
    SyncRequest,
    SyncResponse,
    ThreadDetailResponse,
    ThreadItemResponse,
    ThreadReadResponse,
    ThreadSummaryResponse,
    TriageExampleResponse,
    TriageFeedbackRequest,
    TriageFeedbackResponse,
    TriageResponse,
)
from app.services import (
    email_account_service,
    email_ai_service,
    email_query_service,
    email_sync_service,
    search_history_service,
)
from app.services.auto_sync_service import sync_account_in_background
from app.services.bootstrap_service import is_bootstrap_completed

router = APIRouter(prefix="/email", tags=["email"])


@router.get("/providers", response_model=list[EmailProviderInfo])
def list_providers() -> list[EmailProviderInfo]:
    settings = get_settings()
    profiles = []
    for name, config in email_profiles.IMAP_PROFILES.items():
        profiles.append(
            {
                "name": name,
                "display_name": config.get("display_name", name),
                "imap_host": config.get("imap_host"),
                "imap_port": config.get("imap_port"),
                "imap_ssl": config.get("imap_ssl"),
                "smtp_host": config.get("smtp_host"),
                "smtp_port": config.get("smtp_port"),
            }
        )
    result: list[EmailProviderInfo] = []
    for provider, meta in email_profiles.PROVIDER_META.items():
        configured = True
        if provider == "gmail":
            configured = bool(settings.gmail_client_id and settings.gmail_client_secret)
        result.append(
            EmailProviderInfo(
                provider=provider,
                display_name=str(meta.get("display_name", provider)),
                auth_type=str(meta.get("auth_type", "password")),
                profiles=profiles if provider == "imap" else [],
                configured=configured,
            )
        )
    return result


@router.get("/accounts", response_model=list[EmailAccountResponse])
def list_accounts(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EmailAccountResponse]:
    accounts = email_account_service.list_accounts(db, user)
    return [EmailAccountResponse(**email_account_service.serialize_account(item)) for item in accounts]


@router.post("/accounts", response_model=EmailAccountResponse, status_code=201)
def create_account(
    payload: EmailAccountCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ip_address: str | None = Depends(get_client_ip),
) -> EmailAccountResponse:
    account = email_account_service.create_account(db, user, payload, ip_address=ip_address)
    return EmailAccountResponse(**email_account_service.serialize_account(account))


@router.post("/accounts/oauth/gmail/start", response_model=GmailOAuthStartResponse)
def gmail_oauth_start(user: User = Depends(get_current_user)) -> GmailOAuthStartResponse:
    state = create_jwt(
        user.id,
        token_type="gmail_oauth",
        extra={"purpose": "gmail_bind"},
        expires_delta=timedelta(minutes=15),
    )
    try:
        auth_url = build_gmail_auth_url(state)
    except ValueError as exc:
        raise AppError("gmail_oauth_not_configured", str(exc), status_code=503) from exc
    return GmailOAuthStartResponse(auth_url=auth_url, state=state)


@router.post("/accounts/oauth/gmail/callback", response_model=EmailAccountResponse)
def gmail_oauth_callback(
    payload: GmailCallbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ip_address: str | None = Depends(get_client_ip),
) -> EmailAccountResponse:
    try:
        state_payload = decode_jwt(payload.state)
    except ValueError as exc:
        raise AuthenticationError("Invalid or expired Gmail OAuth state.", code="invalid_oauth_state") from exc
    if state_payload.get("type") != "gmail_oauth" or state_payload.get("sub") != user.id:
        raise AuthenticationError("Gmail OAuth state does not belong to the current user.", code="invalid_oauth_state")
    tokens = exchange_gmail_code(payload.code)
    profile = fetch_gmail_profile(tokens)
    email_address = str(profile.get("emailAddress", "")).strip().lower()
    if not email_address:
        raise AppError("gmail_profile_missing", "Gmail did not return an email address.", status_code=400)
    scopes = str(tokens.get("scope", "")).split()
    account = email_account_service.upsert_gmail_account(
        db,
        user,
        email_address=email_address,
        tokens=tokens,
        scopes=scopes,
        ip_address=ip_address,
    )
    return EmailAccountResponse(**email_account_service.serialize_account(account))


@router.patch("/accounts/{account_id}", response_model=EmailAccountResponse)
def update_account(
    account_id: str,
    payload: EmailAccountUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ip_address: str | None = Depends(get_client_ip),
) -> EmailAccountResponse:
    account = email_account_service.update_account(
        db, user, account_id, payload, ip_address=ip_address
    )
    return EmailAccountResponse(**email_account_service.serialize_account(account))


@router.delete("/accounts/{account_id}", response_model=MessageResponse)
def delete_account(
    account_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ip_address: str | None = Depends(get_client_ip),
) -> MessageResponse:
    email_account_service.delete_account(db, user, account_id, ip_address=ip_address)
    return MessageResponse(message="Mailbox unbound.")


@router.post("/accounts/{account_id}/watch", response_model=GmailWatchResponse)
def configure_gmail_watch(
    account_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailWatchResponse:
    result = email_account_service.configure_gmail_watch(db, user, account_id)
    return GmailWatchResponse(**result)


@router.post("/webhooks/gmail")
def gmail_pubsub_webhook(
    background_tasks: BackgroundTasks,
    token: str | None = Query(default=None),
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    expected = settings.gmail_pubsub_webhook_token
    if not expected or token != expected:
        raise AppError(
            "invalid_webhook_token",
            "Invalid Gmail webhook token.",
            status_code=403,
        )
    message = payload.get("message") if isinstance(payload, dict) else None
    raw_data = message.get("data") if isinstance(message, dict) else None
    if not isinstance(raw_data, str) or not raw_data:
        raise AppError("invalid_webhook_payload", "Missing Pub/Sub message data.", status_code=400)
    try:
        padded = raw_data + "=" * (-len(raw_data) % 4)
        envelope = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise AppError(
            "invalid_webhook_payload", "Could not decode Pub/Sub message data.", status_code=400
        ) from exc
    email_address = str(envelope.get("emailAddress") or "").strip().lower()
    history_id = str(envelope.get("historyId") or "")
    if not email_address:
        raise AppError(
            "invalid_webhook_payload", "Missing emailAddress in Pub/Sub payload.", status_code=400
        )
    account = db.scalar(
        select(EmailAccount).where(
            EmailAccount.provider == "gmail",
            func.lower(EmailAccount.email_address) == email_address,
        )
    )
    if account is None:
        return {"status": "ignored", "reason": "account_not_found"}
    if not account.sync_enabled:
        return {"status": "ignored", "reason": "sync_disabled"}
    background_tasks.add_task(sync_account_in_background, account.id, account.user_id)
    return {"status": "accepted", "account_id": account.id, "history_id": history_id}


@router.post("/accounts/{account_id}/sync", response_model=SyncResponse)
def sync_account(
    account_id: str,
    payload: SyncRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ip_address: str | None = Depends(get_client_ip),
) -> SyncResponse:
    payload = payload or SyncRequest()
    result = email_sync_service.sync_account(
        db,
        user,
        account_id,
        since_days=payload.since_days,
        limit=payload.limit,
        ip_address=ip_address,
    )
    return SyncResponse(**result)


@router.get("/folders", response_model=list[FolderResponse])
def list_folders(
    account_ids: list[str] | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FolderResponse]:
    folders = email_query_service.list_folders(db, user, account_ids)
    return [
        FolderResponse(
            id=folder.id,
            account_id=folder.account_id,
            provider_folder_id=folder.provider_folder_id,
            name=folder.name,
            role=folder.role,
            unread_count=folder.unread_count,
            is_selectable=folder.is_selectable,
        )
        for folder in folders
    ]


@router.get("/threads", response_model=list[ThreadItemResponse])
def list_threads(
    account_ids: list[str] | None = Query(default=None),
    unread: bool | None = Query(default=None),
    important: bool | None = Query(default=None),
    has_attachments: bool | None = Query(default=None),
    label: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ThreadItemResponse]:
    items = email_query_service.list_threads(
        db,
        user,
        account_ids=account_ids,
        unread=unread,
        important=important,
        has_attachments=has_attachments,
        label=label,
        limit=limit,
        offset=offset,
    )
    return [ThreadItemResponse(**item) for item in items]


@router.get("/threads/{thread_id}", response_model=ThreadDetailResponse)
def get_thread(
    thread_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadDetailResponse:
    return ThreadDetailResponse(**email_query_service.get_thread_detail(db, user, thread_id))


@router.post("/threads/{thread_id}/read", response_model=ThreadReadResponse)
def mark_thread_read(
    thread_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadReadResponse:
    return ThreadReadResponse(**email_query_service.mark_thread_read(db, user, thread_id))


@router.get("/messages", response_model=list[MessageSummaryResponse])
def list_messages(
    account_ids: list[str] | None = Query(default=None),
    folder_id: str | None = Query(default=None),
    thread_id: str | None = Query(default=None),
    unread: bool | None = Query(default=None),
    important: bool | None = Query(default=None),
    has_attachments: bool | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageSummaryResponse]:
    from datetime import datetime

    def _parse(value: str | None):
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    items = email_query_service.list_messages(
        db,
        user,
        account_ids=account_ids,
        folder_id=folder_id,
        thread_id=thread_id,
        unread=unread,
        important=important,
        has_attachments=has_attachments,
        date_from=_parse(date_from),
        date_to=_parse(date_to),
        limit=limit,
        offset=offset,
    )
    return [MessageSummaryResponse(**item) for item in items]


@router.post("/search", response_model=SearchResponse)
def search_emails(
    payload: SearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponse:
    result = email_query_service.search_messages(
        db,
        user,
        query=payload.query,
        scope=payload.scope,
        account_ids=payload.account_ids,
        date_from=payload.date_from,
        date_to=payload.date_to,
        folder_role=payload.folder_role,
        unread=payload.unread,
        has_attachments=payload.has_attachments,
        limit=payload.limit,
    )
    search_history_service.record_search(
        db,
        user,
        query=payload.query,
        kind="search",
        scope=payload.scope,
        account_ids=payload.account_ids,
        result_count=result.get("total", len(result.get("results", []))),
        meta={
            "filters": {
                "date_from": payload.date_from.isoformat() if payload.date_from else None,
                "date_to": payload.date_to.isoformat() if payload.date_to else None,
                "folder_role": payload.folder_role,
                "unread": payload.unread,
                "has_attachments": payload.has_attachments,
            }
        },
    )
    db.commit()
    return SearchResponse(**result)


@router.get("/search-history", response_model=list[SearchHistoryItem])
def list_search_history(
    limit: int = Query(default=8, ge=1, le=50),
    kind: str | None = Query(default=None, max_length=16),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SearchHistoryItem]:
    return [
        SearchHistoryItem(**item)
        for item in search_history_service.list_history(db, user, limit=limit, kind=kind)
    ]


@router.delete("/search-history", response_model=MessageResponse)
def clear_search_history(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    removed = search_history_service.clear_history(db, user)
    db.commit()
    return MessageResponse(message=f"Cleared {removed} search history items.")


@router.post("/ask", response_model=AskResponse)
def ask_emails(
    payload: AskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AskResponse:
    result = email_ai_service.ask_email_question(db, user, payload)
    search_history_service.record_search(
        db,
        user,
        query=payload.question,
        kind="qa",
        scope=payload.scope,
        account_ids=payload.account_ids,
        result_count=len(result.get("citations", [])),
    )
    db.commit()
    return AskResponse(**result)


@router.post("/threads/{thread_id}/summary", response_model=ThreadSummaryResponse)
def summarize_thread(
    thread_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ThreadSummaryResponse:
    result = email_ai_service.summarize_thread(db, user, thread_id)
    return ThreadSummaryResponse(**result)


@router.post("/messages/{message_id}/triage", response_model=TriageResponse)
def triage_message(
    message_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TriageResponse:
    result = email_ai_service.triage_message(db, user, message_id)
    return TriageResponse(**result)


@router.put("/messages/{message_id}/triage", response_model=TriageFeedbackResponse)
def submit_triage_feedback(
    message_id: str,
    payload: TriageFeedbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TriageFeedbackResponse:
    result = email_ai_service.submit_triage_feedback(db, user, message_id, payload)
    return TriageFeedbackResponse(**result)


@router.get("/triage/examples", response_model=list[TriageExampleResponse])
def list_triage_examples(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TriageExampleResponse]:
    return [
        TriageExampleResponse(**item)
        for item in email_ai_service.list_triage_examples(db, user)
    ]


@router.delete("/triage/examples/{example_id}", response_model=MessageResponse)
def delete_triage_example(
    example_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    email_ai_service.delete_triage_example(db, user, example_id)
    return MessageResponse(message="Calibration example deleted.")


@router.post("/digest", response_model=DigestResponse)
def daily_digest(
    payload: DigestRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DigestResponse:
    result = email_ai_service.generate_digest(db, user, payload or DigestRequest())
    return DigestResponse(**result)


@router.get("/status")
def email_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return {
        "accounts": len(email_account_service.list_accounts(db, user)),
        "bootstrap_completed": is_bootstrap_completed(db),
    }
