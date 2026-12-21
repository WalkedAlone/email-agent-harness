"""Generic IMAP connector with RFC 2047 and Chinese charset handling."""

from __future__ import annotations

import email
import imaplib
import re
import smtplib
import ssl
from datetime import UTC, timedelta
from email.header import decode_header
from email.message import EmailMessage as MimeEmailMessage
from email.utils import formataddr, getaddresses, make_msgid, parsedate_to_datetime
from typing import Any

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
    UnsupportedCapabilityError,
)
from app.core.text import clean_snippet, clean_text
from app.core.time import ensure_utc, utc_now

DEFAULT_CHARSETS = ["utf-8", "gb18030", "gbk", "big5", "latin-1"]

_ROLE_FLAGS = {
    "\\inbox": "inbox",
    "\\sent": "sent",
    "\\drafts": "drafts",
    "\\trash": "trash",
    "\\junk": "spam",
    "\\archive": "archive",
}
_ROLE_NAMES = {
    "inbox": "inbox",
    "收件箱": "inbox",
    "sent": "sent",
    "sent items": "sent",
    "sent messages": "sent",
    "已发送": "sent",
    "已发送邮件": "sent",
    "drafts": "drafts",
    "草稿": "drafts",
    "草稿箱": "drafts",
    "trash": "trash",
    "已删除": "trash",
    "已删除邮件": "trash",
    "junk": "spam",
    "spam": "spam",
    "垃圾邮件": "spam",
    "archive": "archive",
    "归档": "archive",
}


def decode_bytes(raw: bytes, charsets: list[str] | None = None) -> str:
    for charset in [*(charsets or []), *DEFAULT_CHARSETS]:
        if not charset:
            continue
        try:
            return raw.decode(charset)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def decode_header_value(value: Any, charsets: list[str] | None = None) -> str:
    if value is None:
        return ""
    text = str(value)
    parts: list[str] = []
    try:
        decoded_parts = decode_header(text)
    except Exception:
        return text
    for chunk, charset in decoded_parts:
        if isinstance(chunk, bytes):
            parts.append(decode_bytes(chunk, [charset] if charset else charsets))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def decode_address_list(value: Any, charsets: list[str] | None = None) -> list[tuple[str, str]]:
    if not value:
        return []
    decoded = decode_header_value(value, charsets)
    result: list[tuple[str, str]] = []
    for name, address in getaddresses([decoded]):
        cleaned = address.strip().lower()
        if cleaned:
            result.append((decode_header_value(name, charsets), cleaned))
    return result


def _strip_angle_brackets(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip()
    if cleaned.startswith("<") and cleaned.endswith(">"):
        cleaned = cleaned[1:-1]
    return cleaned or None


def _parse_date(value: str | None) -> Any:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return ensure_utc(parsed)
    except Exception:
        return None


def _html_to_text(html_content: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html_content)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return clean_text(text)


def parse_raw_message(
    raw_bytes: bytes,
    *,
    uid: str | None = None,
    flags: list[str] | None = None,
    charsets: list[str] | None = None,
) -> RawMessage:
    msg = email.message_from_bytes(raw_bytes)
    all_charsets = [*(charsets or []), *DEFAULT_CHARSETS]
    subject = decode_header_value(msg.get("Subject", ""), all_charsets)
    from_pairs = decode_address_list(msg.get("From", ""), all_charsets)
    from_name, from_address = from_pairs[0] if from_pairs else ("", "")
    to_addresses = [address for _name, address in decode_address_list(msg.get("To", ""), all_charsets)]
    cc_addresses = [address for _name, address in decode_address_list(msg.get("Cc", ""), all_charsets)]
    bcc_addresses = [address for _name, address in decode_address_list(msg.get("Bcc", ""), all_charsets)]

    rfc_message_id = _strip_angle_brackets(msg.get("Message-ID"))
    in_reply_to = _strip_angle_brackets(msg.get("In-Reply-To"))
    raw_refs = decode_header_value(msg.get("References", ""), all_charsets)
    references = [
        ref.strip().strip("<>")
        for ref in re.findall(r"<[^>]+>", raw_refs)
        if ref.strip().strip("<>")
    ]
    if not references and raw_refs:
        references = [item for item in raw_refs.split() if item]

    body_text = ""
    body_html = ""
    attachments: list[AttachmentInfo] = []
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.is_multipart():
            continue
        disposition = (part.get_content_disposition() or "").lower()
        filename = decode_header_value(part.get_filename(), all_charsets)
        if disposition == "attachment" or filename:
            payload = part.get_payload(decode=True) or b""
            attachments.append(
                AttachmentInfo(
                    provider_attachment_id=part.get("Content-ID"),
                    filename=filename or "attachment",
                    mime_type=part.get_content_type() or "application/octet-stream",
                    size_bytes=len(payload),
                    sha256=None,
                    content=payload,
                )
            )
            continue
        content_type = (part.get_content_type() or "").lower()
        payload = part.get_payload(decode=True)
        if payload is None:
            payload_obj = part.get_payload()
            payload = payload_obj.encode("utf-8") if isinstance(payload_obj, str) else b""
        charset = part.get_content_charset()
        decoded = decode_bytes(payload, [charset] if charset else all_charsets)
        if content_type == "text/plain" and not body_text:
            body_text = clean_text(decoded)
        elif content_type == "text/html" and not body_html:
            body_html = decoded

    if not body_text and body_html:
        body_text = _html_to_text(body_html)
    snippet = clean_snippet(body_text)
    sent_at = _parse_date(msg.get("Date")) or utc_now()
    provider_message_id = str(uid) if uid else (rfc_message_id or f"imap-{sent_at.timestamp()}")
    thread_key = (
        (references[0] if references else None)
        or in_reply_to
        or rfc_message_id
        or subject.strip().lower()
        or provider_message_id
    )
    flag_list = list(flags or [])
    is_read = "\\Seen" in flag_list
    is_important = "\\Flagged" in flag_list or "$Important" in flag_list
    return RawMessage(
        provider_message_id=provider_message_id,
        provider_thread_id=thread_key,
        from_address=from_address,
        from_name=from_name,
        to_addresses=to_addresses,
        cc_addresses=cc_addresses,
        bcc_addresses=bcc_addresses,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        snippet=snippet,
        sent_at=sent_at,
        received_at=sent_at,
        rfc_message_id=rfc_message_id,
        in_reply_to=in_reply_to,
        references=references,
        labels=[],
        flags=flag_list,
        is_read=is_read,
        is_important=is_important,
        attachments=attachments,
    )


def _decode_folder_name(raw_name: str) -> str:
    name = raw_name.strip().strip('"')
    try:
        decoder = getattr(imaplib.IMAP4, "_decode_utf7", None)
        if decoder is not None:
            return decoder(name)
    except Exception:
        pass
    return name


def _role_from_folder(name: str, flags: list[str]) -> str:
    for flag in flags:
        role = _ROLE_FLAGS.get(flag.lower())
        if role:
            return role
    lowered = name.strip().lower()
    for key, role in _ROLE_NAMES.items():
        if lowered == key or lowered.startswith(key):
            return role
    return "other"


class ImapConnector:
    provider = "imap"
    client_id = '("name" "EmailAgentHarness" "version" "0.1.0" "vendor" "EmailAgentHarness")'

    def __init__(self, profile_config: dict[str, Any]) -> None:
        self.config = dict(profile_config)
        self.charsets = [str(item) for item in self.config.get("encodings", [])] or DEFAULT_CHARSETS

    def _send_client_id(self, client: imaplib.IMAP4) -> None:
        """Send RFC 2971 ID; 163/126 reject folder selection with Unsafe Login otherwise."""
        try:
            client.xatom("ID", self.client_id)
        except Exception:
            # Servers that do not implement ID may reject the command; ignore.
            pass

    def _select_folder(
        self, client: imaplib.IMAP4, mailbox: str, *, readonly: bool = True
    ) -> tuple[str, list[Any]]:
        typ, data = client.select(mailbox, readonly=readonly)
        if typ != "OK" and readonly:
            # Some providers reject EXAMINE; fall back to SELECT.
            typ, data = client.select(mailbox, readonly=False)
        return str(typ), list(data or [])

    @staticmethod
    def _response_text(data: list[Any]) -> str:
        parts: list[str] = []
        for item in data or []:
            if isinstance(item, bytes):
                parts.append(item.decode("utf-8", errors="replace"))
            elif item is not None:
                parts.append(str(item))
        return " ".join(parts).strip()

    def capabilities(self) -> dict[str, Any]:
        return {
            "sync": True,
            "send": bool(self.config.get("smtp_host")),
            "search": False,
            "attachments_metadata": True,
            "idle": bool(self.config.get("idle", False)),
        }

    def send(self, context: AccountContext, message: OutgoingMessage) -> SendResult:
        smtp_host = self.config.get("smtp_host")
        if not smtp_host:
            raise UnsupportedCapabilityError("SMTP is not configured for this mailbox.")
        username = context.credentials.get("username") or context.email_address
        password = context.credentials.get("password") or context.credentials.get("auth_code")
        if not password:
            raise AuthExpiredError("Mailbox authorization code/password is missing.")
        smtp_port = int(self.config.get("smtp_port", 465))
        use_ssl = bool(self.config.get("smtp_ssl", True))
        mime = MimeEmailMessage()
        mime["From"] = formataddr((context.email_address, context.email_address))
        mime["To"] = ", ".join(message.to_addresses)
        if message.cc_addresses:
            mime["Cc"] = ", ".join(message.cc_addresses)
        if message.bcc_addresses:
            mime["Bcc"] = ", ".join(message.bcc_addresses)
        mime["Subject"] = message.subject
        message_id = make_msgid()
        mime["Message-ID"] = message_id
        if message.in_reply_to:
            mime["In-Reply-To"] = f"<{message.in_reply_to.strip('<>')}>"
        if message.references:
            mime["References"] = " ".join(f"<{ref.strip('<>')}>" for ref in message.references)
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
        recipients = [*message.to_addresses, *message.cc_addresses, *message.bcc_addresses]
        try:
            if use_ssl:
                server: smtplib.SMTP = smtplib.SMTP_SSL(
                    smtp_host,
                    smtp_port,
                    timeout=30,
                    context=ssl.create_default_context(),
                )
            else:
                server = smtplib.SMTP(smtp_host, smtp_port, timeout=30)
                try:
                    server.ehlo()
                    if server.has_extn("starttls"):
                        server.starttls(context=ssl.create_default_context())
                        server.ehlo()
                except smtplib.SMTPException:
                    pass
            server.login(username, password)
            server.send_message(mime, from_addr=context.email_address, to_addrs=recipients)
            server.quit()
        except smtplib.SMTPAuthenticationError as exc:
            raise AuthExpiredError("SMTP authentication failed; please re-authorize this mailbox.") from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise TransientError(f"SMTP send failed: {exc}") from exc
        return SendResult(provider_message_id=message_id)

    def _connect(self, context: AccountContext) -> imaplib.IMAP4:
        host = self.config.get("imap_host")
        if not host:
            raise PermanentError("IMAP host is not configured for this account.")
        port = int(self.config.get("imap_port", 993))
        use_ssl = bool(self.config.get("imap_ssl", True))
        username = context.credentials.get("username") or context.email_address
        password = context.credentials.get("password") or context.credentials.get("auth_code")
        if not password:
            raise AuthExpiredError("Mailbox authorization code/password is missing.")
        try:
            if use_ssl:
                client: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                    host=host,
                    port=port,
                    ssl_context=ssl.create_default_context(),
                    timeout=30,
                )
            else:
                client = imaplib.IMAP4(host=host, port=port, timeout=30)
            client.login(username, password)
            self._send_client_id(client)
            return client
        except imaplib.IMAP4.error as exc:
            text = str(exc).lower()
            if "auth" in text or "login" in text or "password" in text:
                raise AuthExpiredError("IMAP authentication failed; please re-authorize this mailbox.") from exc
            raise PermanentError(f"IMAP error: {exc}") from exc
        except (TimeoutError, OSError, ssl.SSLError) as exc:
            raise TransientError(f"IMAP connection failed: {exc}") from exc

    def test_connection(self, context: AccountContext) -> None:
        client = self._connect(context)
        try:
            typ, data = self._select_folder(client, "INBOX", readonly=True)
            if typ != "OK":
                detail = self._response_text(data)
                raise PermanentError(
                    f"IMAP INBOX selection failed{': ' + detail if detail else '.'}"
                )
        finally:
            self._close(client)

    def _close(self, client: imaplib.IMAP4) -> None:
        try:
            client.logout()
        except Exception:
            pass

    def list_folders(self, context: AccountContext) -> list[FolderInfo]:
        client = self._connect(context)
        try:
            typ, data = client.list()
            if typ != "OK":
                raise PermanentError("IMAP folder listing failed.")
            folders: list[FolderInfo] = []
            pattern = re.compile(r'^\((?P<flags>[^)]*)\)\s+(?P<delim>"[^"]*"|NIL)\s+(?P<name>.+)$')
            for raw_line in data or []:
                if raw_line is None:
                    continue
                line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else str(raw_line)
                match = pattern.match(line.strip())
                if not match:
                    continue
                flags = [item.strip() for item in match.group("flags").split() if item.strip()]
                raw_name = match.group("name").strip()
                name = _decode_folder_name(raw_name)
                role = _role_from_folder(name, flags)
                folders.append(
                    FolderInfo(
                        provider_folder_id=raw_name.strip('"'),
                        name=name,
                        role=role,
                        is_selectable=True,
                    )
                )
            return folders
        finally:
            self._close(client)

    def fetch_message(
        self, context: AccountContext, folder: FolderInfo, provider_message_id: str
    ) -> RawMessage | None:
        try:
            uid_value = int(provider_message_id)
        except (TypeError, ValueError):
            return None
        client = self._connect(context)
        try:
            typ, data = self._select_folder(
                client, f'"{folder.provider_folder_id}"', readonly=True
            )
            if typ != "OK":
                return None
            typ, fetch_data = client.uid("FETCH", str(uid_value), "(FLAGS BODY.PEEK[])")
            if typ != "OK":
                return None
            raw_bytes: bytes | None = None
            flags: list[str] = []
            for item in fetch_data or []:
                if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
                    header_part = item[0] if isinstance(item[0], (bytes, bytearray)) else b""
                    raw_bytes = bytes(item[1])
                    flags_match = re.search(rb"FLAGS \(([^)]*)\)", header_part, re.IGNORECASE)
                    if flags_match:
                        flags = [
                            flag.decode("ascii", errors="ignore")
                            for flag in flags_match.group(1).split()
                        ]
                    break
            if raw_bytes is None:
                return None
            return parse_raw_message(
                raw_bytes,
                uid=str(uid_value),
                flags=flags,
                charsets=self.charsets,
            )
        except imaplib.IMAP4.error as exc:
            raise TransientError(f"IMAP fetch error: {exc}") from exc
        finally:
            self._close(client)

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
        client = self._connect(context)
        try:
            typ, data = self._select_folder(
                client, f'"{folder.provider_folder_id}"', readonly=True
            )
            if typ != "OK":
                detail = self._response_text(data)
                raise PermanentError(
                    f"Could not select IMAP folder {folder.name!r}{': ' + detail if detail else '.'}"
                )
            current_uid_validity = uid_validity
            try:
                _typ, uid_validity_data = client.response("UIDVALIDITY")
                if uid_validity_data and uid_validity_data[0]:
                    value = uid_validity_data[0]
                    current_uid_validity = value.decode() if isinstance(value, bytes) else str(value)
            except Exception:
                pass

            last_uid = 0
            if cursor and (uid_validity is None or uid_validity == current_uid_validity):
                try:
                    last_uid = int(cursor)
                except ValueError:
                    last_uid = 0

            if last_uid <= 0:
                since = (utc_now() - timedelta(days=max(1, since_days))).strftime("%d-%b-%Y")
                typ, search_data = client.uid("SEARCH", None, "SINCE", since)
            else:
                typ, search_data = client.uid("SEARCH", None, f"UID {last_uid + 1}:*")
            if typ != "OK":
                raise TransientError("IMAP UID search failed.")
            raw_uids: list[int] = []
            for chunk in search_data or []:
                if not chunk:
                    continue
                for item in chunk.split():
                    try:
                        uid_value = int(item)
                    except ValueError:
                        continue
                    if uid_value > last_uid:
                        raw_uids.append(uid_value)
            raw_uids = sorted(set(raw_uids))
            page_uids = raw_uids[: max(1, limit)]
            has_more = len(raw_uids) > len(page_uids)
            messages: list[RawMessage] = []
            last_processed = last_uid
            for uid_value in page_uids:
                typ, fetch_data = client.uid("FETCH", str(uid_value), "(FLAGS BODY.PEEK[])")
                if typ != "OK":
                    continue
                raw_bytes: bytes | None = None
                flags: list[str] = []
                for item in fetch_data or []:
                    if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], (bytes, bytearray)):
                        header_part = item[0] if isinstance(item[0], (bytes, bytearray)) else b""
                        raw_bytes = bytes(item[1])
                        flags_match = re.search(rb"FLAGS \(([^)]*)\)", header_part, flags=re.IGNORECASE)
                        if flags_match:
                            flags = [flag.decode("ascii", errors="ignore") for flag in flags_match.group(1).split()]
                        break
                if raw_bytes is None:
                    continue
                message = parse_raw_message(
                    raw_bytes,
                    uid=str(uid_value),
                    flags=flags,
                    charsets=self.charsets,
                )
                messages.append(message)
                last_processed = uid_value
            next_cursor = str(last_processed) if last_processed else cursor
            return SyncPage(
                messages=messages,
                next_cursor=next_cursor,
                has_more=has_more,
                uid_validity=current_uid_validity,
            )
        except imaplib.IMAP4.error as exc:
            raise TransientError(f"IMAP sync error: {exc}") from exc
        finally:
            self._close(client)
