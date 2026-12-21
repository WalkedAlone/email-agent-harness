"""Gmail API connector and OAuth helpers (read-only sync plus send)."""

from __future__ import annotations

import base64
import logging
from datetime import UTC, datetime
from email.message import EmailMessage as MimeEmailMessage
from email.utils import formataddr, make_msgid
from typing import Any
from urllib.parse import urlencode

import httpx

from app.connectors.email.base import (
    AccountContext,
    AttachmentInfo,
    AuthExpiredError,
    FolderInfo,
    OutgoingMessage,
    PermanentError,
    RawMessage,
    SendResult,
    SyncPage,
    TransientError,
)
from app.connectors.email.imap import decode_header_value
from app.core.config import get_settings
from app.core.text import clean_snippet, clean_text
from app.core.time import utc_now

GMAIL_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GMAIL_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
logger = logging.getLogger(__name__)

_LABEL_ROLES = {
    "INBOX": "inbox",
    "SENT": "sent",
    "DRAFT": "drafts",
    "TRASH": "trash",
    "SPAM": "spam",
    "ALL": "archive",
}


def build_gmail_auth_url(state: str) -> str:
    settings = get_settings()
    if not settings.gmail_client_id:
        raise ValueError("Gmail OAuth client is not configured. Set HARNESS_GMAIL_CLIENT_ID.")
    params = {
        "client_id": settings.gmail_client_id,
        "redirect_uri": settings.gmail_redirect_uri,
        "response_type": "code",
        "scope": settings.gmail_scopes,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{GMAIL_AUTH_URL}?{urlencode(params)}"


def exchange_gmail_code(code: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.gmail_client_id or not settings.gmail_client_secret:
        raise ValueError("Gmail OAuth client is not configured.")
    try:
        response = httpx.post(
            GMAIL_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.gmail_client_id,
                "client_secret": settings.gmail_client_secret,
                "redirect_uri": settings.gmail_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=settings.model_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise TransientError(f"Gmail token exchange failed: {exc}") from exc
    if response.status_code >= 400:
        raise AuthExpiredError("Gmail OAuth code exchange failed or was denied.")
    return response.json()


def fetch_gmail_profile(tokens: dict[str, Any]) -> dict[str, Any]:
    access_token = tokens.get("access_token")
    if not access_token:
        raise AuthExpiredError("Gmail access token is missing.")
    try:
        response = httpx.get(
            f"{GMAIL_API_BASE}/profile",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=get_settings().model_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise TransientError(f"Gmail profile request failed: {exc}") from exc
    if response.status_code in (401, 403):
        raise AuthExpiredError("Gmail authorization expired.")
    if response.status_code >= 400:
        raise PermanentError(f"Gmail profile request failed: {response.status_code}")
    return response.json()


def _decode_gmail_bytes(data: str | None) -> bytes:
    if not data:
        return b""
    padded = data + "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:
        return b""


def _decode_gmail_body(data: str | None) -> str:
    if not data:
        return ""
    return _decode_gmail_bytes(data).decode("utf-8", errors="replace")


def _walk_payload(
    payload: dict[str, Any],
    *,
    text_parts: list[str],
    html_parts: list[str],
    attachments: list[AttachmentInfo],
) -> None:
    mime_type = str(payload.get("mimeType", ""))
    filename = str(payload.get("filename", "") or "")
    body = payload.get("body") or {}
    attachment_id = body.get("attachmentId")
    if filename or attachment_id:
        attachments.append(
            AttachmentInfo(
                provider_attachment_id=attachment_id,
                filename=filename or "attachment",
                mime_type=mime_type or "application/octet-stream",
                size_bytes=int(body.get("size", 0) or 0),
            )
        )
    else:
        data = _decode_gmail_body(body.get("data"))
        if mime_type == "text/plain" and data:
            text_parts.append(data)
        elif mime_type == "text/html" and data:
            html_parts.append(data)
    for part in payload.get("parts") or []:
        if isinstance(part, dict):
            _walk_payload(part, text_parts=text_parts, html_parts=html_parts, attachments=attachments)


def parse_gmail_message(data: dict[str, Any]) -> RawMessage:
    payload = data.get("payload") or {}
    headers: dict[str, str] = {}
    for header in payload.get("headers") or []:
        if isinstance(header, dict):
            headers[str(header.get("name", "")).lower()] = str(header.get("value", ""))
    text_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[AttachmentInfo] = []
    _walk_payload(payload, text_parts=text_parts, html_parts=html_parts, attachments=attachments)
    body_text = "\n".join(text_parts).strip()
    body_html = "\n".join(html_parts).strip()
    if not body_text and data.get("snippet"):
        body_text = str(data.get("snippet"))
    if body_text:
        body_text = clean_text(body_text)
    sent_at = utc_now()
    try:
        internal_ms = int(data.get("internalDate", 0))
        if internal_ms > 0:
            sent_at = datetime.fromtimestamp(internal_ms / 1000, tz=UTC)
    except (TypeError, ValueError):
        pass
    from_value = decode_header_value(headers.get("from", ""))
    from_name = ""
    from_address = from_value
    if "<" in from_value and ">" in from_value:
        from_name = from_value.split("<", 1)[0].strip().strip('"')
        from_address = from_value.split("<", 1)[1].split(">", 1)[0].strip().lower()

    def _addresses(header_name: str) -> list[str]:
        raw = headers.get(header_name, "")
        return [part.strip().lower() for part in raw.split(",") if "@" in part]

    labels = [str(label) for label in (data.get("labelIds") or [])]
    references = [
        ref.strip("<>")
        for ref in headers.get("references", "").split()
        if ref.strip("<>")
    ]
    rfc_message_id = headers.get("message-id", "").strip().strip("<>") or None
    return RawMessage(
        provider_message_id=str(data.get("id", "")),
        provider_thread_id=str(data.get("threadId") or data.get("id", "")),
        from_address=from_address,
        from_name=from_name,
        to_addresses=_addresses("to"),
        cc_addresses=_addresses("cc"),
        bcc_addresses=_addresses("bcc"),
        subject=decode_header_value(headers.get("subject", "")),
        body_text=body_text,
        body_html=body_html,
        snippet=clean_snippet(str(data.get("snippet", "")) or body_text, 240),
        sent_at=sent_at,
        received_at=sent_at,
        rfc_message_id=rfc_message_id,
        in_reply_to=headers.get("in-reply-to", "").strip().strip("<>") or None,
        references=references,
        labels=labels,
        is_read="UNREAD" not in labels,
        is_important="IMPORTANT" in labels,
        attachments=attachments,
    )


class GmailConnector:
    provider = "gmail"

    def __init__(self) -> None:
        self.settings = get_settings()

    def send(self, context: AccountContext, message: OutgoingMessage) -> SendResult:
        mime = MimeEmailMessage()
        mime["From"] = formataddr((context.email_address, context.email_address))
        mime["To"] = ", ".join(message.to_addresses)
        if message.cc_addresses:
            mime["Cc"] = ", ".join(message.cc_addresses)
        if message.bcc_addresses:
            mime["Bcc"] = ", ".join(message.bcc_addresses)
        mime["Subject"] = message.subject
        mime["Message-ID"] = make_msgid()
        if message.in_reply_to:
            mime["In-Reply-To"] = f"<{message.in_reply_to.strip('<>')}>"
        if message.references:
            mime["References"] = " ".join(
                f"<{ref.strip('<>')}>" for ref in message.references
            )
        mime.set_content(message.body_text or "")
        if message.body_html:
            mime.add_alternative(message.body_html, subtype="html")
        for attachment in message.attachments:
            if attachment.content is None:
                continue
            content_type = (attachment.mime_type or "application/octet-stream").split(";", 1)[0]
            maintype, _, subtype = content_type.partition("/")
            if not maintype or not subtype:
                maintype, subtype = "application", "octet-stream"
            mime.add_attachment(
                attachment.content,
                maintype=maintype,
                subtype=subtype,
                filename=attachment.filename or "attachment",
            )
        raw = base64.urlsafe_b64encode(mime.as_bytes()).decode("ascii")
        response = self._request(
            context, "POST", "/messages/send", json_body={"raw": raw}
        )
        payload = response.json()
        message_id = str(payload.get("id") or "").strip()
        if not message_id:
            raise PermanentError("Gmail send response did not include a message id.")
        return SendResult(provider_message_id=message_id)

    def capabilities(self) -> dict[str, Any]:
        return {
            "sync": True,
            "send": True,
            "search": True,
            "attachments_metadata": True,
            "watch": True,
        }

    def _access_token(self, context: AccountContext, *, force: bool = False) -> str:
        token = context.credentials.get("access_token")
        expires_at = context.credentials.get("expires_at")
        now = int(utc_now().timestamp())
        try:
            expires_ts = int(float(expires_at)) if expires_at is not None else None
        except (TypeError, ValueError):
            expires_ts = None
        if not force and token and (expires_ts is None or expires_ts > now + 60):
            return str(token)
        refresh_token = context.credentials.get("refresh_token")
        if not refresh_token:
            raise AuthExpiredError("Gmail refresh token is missing; please re-authorize.")
        client_id = self.settings.gmail_client_id or context.config.get("client_id")
        client_secret = self.settings.gmail_client_secret or context.config.get("client_secret")
        if not client_id or not client_secret:
            raise AuthExpiredError("Gmail OAuth client is not configured.")
        try:
            response = httpx.post(
                GMAIL_TOKEN_URL,
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=self.settings.model_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise TransientError(f"Gmail token refresh failed: {exc}") from exc
        if response.status_code in (400, 401):
            raise AuthExpiredError("Gmail refresh token expired or revoked; please re-authorize.")
        if response.status_code >= 500:
            raise TransientError(f"Gmail token refresh failed: {response.status_code}")
        if response.status_code >= 400:
            raise PermanentError(f"Gmail token refresh failed: {response.status_code}")
        payload = response.json()
        token = payload.get("access_token")
        if not token:
            raise AuthExpiredError("Gmail refresh did not return an access token.")
        context.credentials["access_token"] = str(token)
        expires_in = payload.get("expires_in")
        try:
            expires_seconds = int(expires_in) if expires_in is not None else 3600
        except (TypeError, ValueError):
            expires_seconds = 3600
        context.credentials["expires_at"] = now + max(60, expires_seconds)
        if payload.get("refresh_token"):
            context.credentials["refresh_token"] = str(payload["refresh_token"])
        if payload.get("scope"):
            context.credentials["scope"] = str(payload["scope"])
        return str(token)

    def _headers(self, context: AccountContext, *, force_refresh: bool = False) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token(context, force=force_refresh)}"}

    def _request(
        self,
        context: AccountContext,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ):
        for attempt in range(2):
            try:
                response = httpx.request(
                    method,
                    f"{GMAIL_API_BASE}{path}",
                    headers=self._headers(context, force_refresh=attempt > 0),
                    params=params,
                    json=json_body,
                    timeout=self.settings.model_timeout_seconds,
                )
            except httpx.HTTPError as exc:
                raise TransientError(f"Gmail request failed: {exc}") from exc
            if response.status_code == 401 and attempt == 0:
                context.credentials.pop("access_token", None)
                context.credentials["expires_at"] = 0
                continue
            if response.status_code == 429:
                raise TransientError("Gmail rate limit reached.")
            if response.status_code in (401, 403):
                raise AuthExpiredError(
                    "Gmail authorization expired or missing required scope; please re-authorize."
                )
            if response.status_code >= 500:
                raise TransientError(f"Gmail request failed: {response.status_code}")
            if response.status_code >= 400:
                raise PermanentError(f"Gmail request failed: {response.status_code}")
            return response
        raise TransientError("Gmail request failed after token refresh.")

    def _get(
        self, context: AccountContext, path: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return self._request(context, "GET", path, params=params).json()

    def test_connection(self, context: AccountContext) -> None:
        self._get(context, "/profile")

    def list_folders(self, context: AccountContext) -> list[FolderInfo]:
        payload = self._get(context, "/labels")
        folders: list[FolderInfo] = []
        for label in payload.get("labels") or []:
            label_id = str(label.get("id", ""))
            if not label_id.startswith("Label_") and label_id not in _LABEL_ROLES and label_id != "IMPORTANT":
                continue
            folders.append(
                FolderInfo(
                    provider_folder_id=label_id,
                    name=str(label.get("name", label_id)),
                    role=_LABEL_ROLES.get(label_id, "other"),
                )
            )
        return folders

    def fetch_message(
        self, context: AccountContext, folder: FolderInfo, provider_message_id: str
    ) -> RawMessage | None:
        return self._fetch_raw_message(context, provider_message_id)

    def watch(self, context: AccountContext, topic_name: str) -> dict[str, str]:
        response = self._request(
            context,
            "POST",
            "/watch",
            json_body={"topicName": topic_name, "labelIds": ["INBOX"]},
        )
        payload = response.json()
        return {
            "history_id": str(payload.get("historyId") or ""),
            "expiration": str(payload.get("expiration") or ""),
        }

    def _fetch_raw_message(self, context: AccountContext, message_id: str) -> RawMessage:
        data = self._get(context, f"/messages/{message_id}", {"format": "full"})
        message = parse_gmail_message(data)
        settings = self.settings
        max_attachments = max(1, settings.max_attachments_per_message)
        for attachment in message.attachments[:max_attachments]:
            if attachment.content is not None or not attachment.provider_attachment_id:
                continue
            if attachment.size_bytes and attachment.size_bytes > settings.max_attachment_bytes:
                continue
            try:
                payload = self._get(
                    context,
                    f"/messages/{message_id}/attachments/{attachment.provider_attachment_id}",
                )
            except (TransientError, PermanentError) as exc:
                logger.warning(
                    "gmail_attachment_fetch_failed",
                    extra={
                        "message_id": message_id,
                        "attachment_id": attachment.provider_attachment_id,
                        "error": str(exc)[:300],
                    },
                )
                continue
            content = _decode_gmail_bytes(str(payload.get("data") or ""))
            if not content or len(content) > settings.max_attachment_bytes:
                continue
            attachment.content = content
            if not attachment.size_bytes:
                attachment.size_bytes = len(content)
        return message

    def sync(
        self,
        context: AccountContext,
        folder: FolderInfo,
        cursor: str | None,
        *,
        limit: int = 100,
        since_days: int = 90,
        uid_validity: str | None = None,
    ) -> SyncPage:
        if cursor and cursor.startswith("history:"):
            history_id = cursor.split(":", 1)[1]
            payload = self._get(
                context,
                "/history",
                {"startHistoryId": history_id, "historyTypes": "messageAdded"},
            )
            message_ids: list[str] = []
            for history in payload.get("history") or []:
                for added in history.get("messagesAdded") or []:
                    message_id = str((added.get("message") or {}).get("id", ""))
                    if message_id and message_id not in message_ids:
                        message_ids.append(message_id)
            messages = [
                self._fetch_raw_message(context, message_id)
                for message_id in message_ids[: max(1, limit)]
            ]
            profile = self._get(context, "/profile")
            next_cursor = f"history:{profile.get('historyId', history_id)}"
            return SyncPage(
                messages=messages,
                next_cursor=next_cursor,
                has_more=len(message_ids) > len(messages),
                uid_validity=next_cursor,
            )

        page_token = cursor.split(":", 1)[1] if cursor and cursor.startswith("page:") else None
        params: dict[str, Any] = {
            "maxResults": max(1, limit),
            "labelIds": folder.provider_folder_id,
        }
        if page_token:
            params["pageToken"] = page_token
        elif since_days > 0:
            params["q"] = f"newer_than:{since_days}d"
        payload = self._get(context, "/messages", params)
        message_refs = payload.get("messages") or []
        messages = [
            self._fetch_raw_message(context, str(item.get("id")))
            for item in message_refs
            if item.get("id")
        ]
        next_page_token = payload.get("nextPageToken")
        if next_page_token:
            next_cursor = f"page:{next_page_token}"
        else:
            profile = self._get(context, "/profile")
            next_cursor = f"history:{profile.get('historyId', utc_now().timestamp())}"
        return SyncPage(
            messages=messages,
            next_cursor=next_cursor,
            has_more=bool(next_page_token),
            uid_validity=next_cursor,
        )
