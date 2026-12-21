"""Deterministic synthetic mailbox connector for local development and tests."""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta

from app.connectors.email.base import (
    AccountContext,
    AttachmentInfo,
    FolderInfo,
    OutgoingMessage,
    RawMessage,
    SendResult,
    SyncPage,
)
from app.core.time import utc_now


def _variant(email_address: str) -> str:
    digest = hashlib.sha256(email_address.lower().encode("utf-8")).hexdigest()
    return "a" if digest[0] in "0123456789abcdef" and int(digest[:2], 16) % 2 == 0 else "b"


def _msg(
    *,
    variant: str,
    index: int,
    folder: str,
    thread: str,
    subject: str,
    from_address: str,
    from_name: str,
    to_addresses: list[str],
    body: str,
    days_ago: float = 0,
    is_read: bool = False,
    is_important: bool = False,
    attachments: list[AttachmentInfo] | None = None,
    references: list[str] | None = None,
    in_reply_to: str | None = None,
    labels: list[str] | None = None,
) -> RawMessage:
    now = utc_now()
    sent = now - timedelta(days=days_ago)
    provider_id = f"mock-{variant}-{index}"
    rfc_id = f"<{provider_id}@mock.local>"
    return RawMessage(
        provider_message_id=provider_id,
        provider_thread_id=thread,
        from_address=from_address,
        from_name=from_name,
        to_addresses=to_addresses,
        subject=subject,
        body_text=body,
        snippet=" ".join(body.split())[:240],
        sent_at=sent,
        received_at=sent,
        rfc_message_id=rfc_id,
        in_reply_to=in_reply_to,
        references=references or [],
        labels=labels or [folder],
        flags=["\\Seen"] if is_read else [],
        is_read=is_read,
        is_important=is_important,
        attachments=attachments or [],
    )


def _build_dataset(email_address: str) -> dict[str, list[RawMessage]]:
    variant = _variant(email_address)
    me = email_address
    inbox: list[RawMessage] = []
    sent: list[RawMessage] = []

    if variant == "a":
        contract_attachment = AttachmentInfo(
            provider_attachment_id="att-contract-1",
            filename="renewal-contract-2026.pdf",
            mime_type="application/pdf",
            size_bytes=482_000,
        )
        contract_notes = AttachmentInfo(
            provider_attachment_id="att-contract-notes-1",
            filename="renewal-contract-notes.txt",
            mime_type="text/plain",
            size_bytes=180,
            content=(
                b"Acme contract renewal notes: final amount 48,000 USD; approval deadline 5pm today; "
                b"signatory is the VP of Operations."
            ),
        )
        inbox.extend(
            [
                _msg(
                    variant=variant,
                    index=1,
                    folder="INBOX",
                    thread="mock-thread-contract",
                    subject="Urgent: Contract renewal approval needed today",
                    from_address="ceo@acme.example",
                    from_name="Alex Chen",
                    to_addresses=[me],
                    body=(
                        "Hi, the Acme customer contract renewal must be signed today. "
                        "Please review the attached renewal contract and approve the final amount. "
                        "This is urgent because the deadline is 5pm today."
                    ),
                    days_ago=0.1,
                    is_important=True,
                    attachments=[contract_attachment, contract_notes],
                    labels=["INBOX", "IMPORTANT"],
                ),
                _msg(
                    variant=variant,
                    index=2,
                    folder="INBOX",
                    thread="mock-thread-contract",
                    subject="Re: Contract renewal approval needed today",
                    from_address="legal@acme.example",
                    from_name="Legal Team",
                    to_addresses=[me],
                    body="Legal has reviewed the contract renewal. Please confirm the approval today.",
                    days_ago=0.05,
                    references=["<mock-a-1@mock.local>"],
                    in_reply_to="<mock-a-1@mock.local>",
                ),
                _msg(
                    variant=variant,
                    index=3,
                    folder="INBOX",
                    thread="mock-thread-kestrel",
                    subject="Project Kestrel milestone next week",
                    from_address="pm@acme.example",
                    from_name="王敏",
                    to_addresses=[me],
                    body=(
                        "项目 Kestrel 下周三需要确认里程碑交付计划，请查看设计文档并更新进度。"
                        "Project Kestrel milestone is next Wednesday; please confirm the delivery plan."
                    ),
                    days_ago=1.0,
                ),
                _msg(
                    variant=variant,
                    index=4,
                    folder="INBOX",
                    thread="mock-thread-newsletter",
                    subject="Weekly deals and newsletter: act now",
                    from_address="newsletter@vendor.example",
                    from_name="Vendor News",
                    to_addresses=[me],
                    body="Act now! This week only: 50% off promotional offers and product news. Unsubscribe anytime.",
                    days_ago=1.5,
                    is_read=True,
                ),
                _msg(
                    variant=variant,
                    index=5,
                    folder="INBOX",
                    thread="mock-thread-security",
                    subject="Security policy update: MFA required",
                    from_address="it-security@acme.example",
                    from_name="IT Security",
                    to_addresses=[me],
                    body="All employees must enable MFA for email access. Read the updated IT security policy in the handbook.",
                    days_ago=2.0,
                ),
                _msg(
                    variant=variant,
                    index=6,
                    folder="INBOX",
                    thread="mock-thread-travel",
                    subject="Invoice for hotel booking in Shanghai",
                    from_address="billing@travel-agency.example",
                    from_name="Travel Agency",
                    to_addresses=[me],
                    body=(
                        "Please find attached the invoice for the hotel booking in Shanghai. "
                        "The total invoice amount is 1250 USD and payment is due Friday."
                    ),
                    days_ago=2.5,
                    attachments=[
                        AttachmentInfo(
                            provider_attachment_id="att-invoice-1",
                            filename="hotel-invoice-shanghai.pdf",
                            mime_type="application/pdf",
                            size_bytes=142_000,
                        )
                    ],
                ),
                _msg(
                    variant=variant,
                    index=7,
                    folder="INBOX",
                    thread="mock-thread-kestrel",
                    subject="Question about delivery schedule",
                    from_address="client@customer.example",
                    from_name="Customer Success",
                    to_addresses=[me],
                    body="Could you share the delivery schedule for the Kestrel project next week?",
                    days_ago=3.0,
                ),
                _msg(
                    variant=variant,
                    index=8,
                    folder="INBOX",
                    thread="mock-thread-expense",
                    subject="Expense report approval threshold update",
                    from_address="finance@acme.example",
                    from_name="Finance Team",
                    to_addresses=[me],
                    body="The expense approval threshold is updated to 5000 CNY. Reports above this limit need manager approval.",
                    days_ago=4.0,
                ),
            ]
        )
        sent.extend(
            [
                _msg(
                    variant=variant,
                    index=9,
                    folder="SENT",
                    thread="mock-thread-travel",
                    subject="Re: Invoice for hotel booking in Shanghai",
                    from_address=me,
                    from_name="Me",
                    to_addresses=["billing@travel-agency.example"],
                    body="Please resend the invoice with the company billing address.",
                    days_ago=1.8,
                    is_read=True,
                ),
                _msg(
                    variant=variant,
                    index=10,
                    folder="SENT",
                    thread="mock-thread-contract",
                    subject="Re: Contract renewal approval needed today",
                    from_address=me,
                    from_name="Me",
                    to_addresses=["ceo@acme.example"],
                    body="Confirmed, I am reviewing the contract now.",
                    days_ago=0.08,
                    is_read=True,
                ),
            ]
        )
    else:
        inbox.extend(
            [
                _msg(
                    variant=variant,
                    index=1,
                    folder="INBOX",
                    thread="mock-thread-payment",
                    subject="紧急：供应商付款审批今天截止",
                    from_address="cfo@acme.example",
                    from_name="周琳",
                    to_addresses=[me],
                    body=(
                        "今天下午五点前必须完成供应商付款审批，请核对发票金额并尽快批准。"
                        "Please approve the vendor payment before 5pm today."
                    ),
                    days_ago=0.08,
                    is_important=True,
                    attachments=[
                        AttachmentInfo(
                            provider_attachment_id="att-payment-1",
                            filename="vendor-invoice-2026.pdf",
                            mime_type="application/pdf",
                            size_bytes=256_000,
                        )
                    ],
                ),
                _msg(
                    variant=variant,
                    index=2,
                    folder="INBOX",
                    thread="mock-thread-expense-policy",
                    subject="财务报销政策更新通知",
                    from_address="finance@acme.example",
                    from_name="财务部",
                    to_addresses=[me],
                    body="新的差旅报销政策已发布，请在员工手册中查看最新标准。超过 5000 元的报销需要部门负责人审批。",
                    days_ago=1.2,
                ),
                _msg(
                    variant=variant,
                    index=3,
                    folder="INBOX",
                    thread="mock-thread-promo",
                    subject="Limited time promotional offer",
                    from_address="marketing@store.example",
                    from_name="Store Marketing",
                    to_addresses=[me],
                    body="Limited time offer just for you. Click now to claim your discount. This is a newsletter.",
                    days_ago=1.4,
                    is_read=True,
                ),
                _msg(
                    variant=variant,
                    index=4,
                    folder="INBOX",
                    thread="mock-thread-meeting",
                    subject="Meeting invitation: Quarterly review",
                    from_address="assistant@acme.example",
                    from_name="Executive Assistant",
                    to_addresses=[me],
                    body="Quarterly review meeting tomorrow at 10:00 in the Oakland office. Join link: https://meet.example.com/quarterly-review",
                    days_ago=2.0,
                ),
                _msg(
                    variant=variant,
                    index=5,
                    folder="INBOX",
                    thread="mock-thread-finance-question",
                    subject="Question about invoice reconciliation",
                    from_address="audit@partner.example",
                    from_name="External Audit",
                    to_addresses=[me],
                    body="Can you confirm the invoice reconciliation for Q4 and share supporting documents?",
                    days_ago=3.0,
                ),
                _msg(
                    variant=variant,
                    index=6,
                    folder="INBOX",
                    thread="mock-thread-hr",
                    subject="Parental leave policy question",
                    from_address="hr@acme.example",
                    from_name="People Team",
                    to_addresses=[me],
                    body="Please review the updated parental leave policy and confirm your team's acknowledgement by Friday.",
                    days_ago=4.0,
                ),
            ]
        )
        sent.append(
            _msg(
                variant=variant,
                index=7,
                folder="SENT",
                thread="mock-thread-finance-question",
                subject="Re: Question about invoice reconciliation",
                from_address=me,
                from_name="Me",
                to_addresses=["audit@partner.example"],
                body="I will share the supporting documents for invoice reconciliation today.",
                days_ago=2.5,
                is_read=True,
            )
        )
    return {"INBOX": inbox, "SENT": sent}


class MockEmailConnector:
    provider = "mock"

    def capabilities(self) -> dict[str, object]:
        return {"sync": True, "send": True, "search": False, "attachments_metadata": True}

    def send(self, context: AccountContext, message: OutgoingMessage) -> SendResult:
        attachment_fingerprint = ",".join(
            f"{item.filename}:{item.size_bytes}" for item in message.attachments
        )
        payload = "|".join(
            [
                context.email_address,
                message.subject,
                message.body_text,
                ",".join(message.to_addresses),
                attachment_fingerprint,
            ]
        )
        provider_id = (
            f"mock-sent-{hashlib.sha256(payload.encode()).hexdigest()[:16]}"
            f"-{uuid.uuid4().hex[:8]}"
        )
        return SendResult(provider_message_id=provider_id)

    def test_connection(self, context: AccountContext) -> None:
        return None

    def fetch_message(
        self, context: AccountContext, folder: FolderInfo, provider_message_id: str
    ) -> RawMessage | None:
        dataset = _build_dataset(context.email_address)
        folder_key = folder.provider_folder_id.upper()
        for message in dataset.get(folder_key, []):
            if message.provider_message_id == provider_message_id:
                return message
        return None

    def list_folders(self, context: AccountContext) -> list[FolderInfo]:
        return [
            FolderInfo(provider_folder_id="INBOX", name="收件箱", role="inbox"),
            FolderInfo(provider_folder_id="SENT", name="已发送", role="sent"),
        ]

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
        if cursor and cursor.startswith("mock:done"):
            return SyncPage(messages=[], next_cursor=cursor, has_more=False, uid_validity="mock-v1")
        offset = 0
        if cursor and cursor.startswith("mock:offset:"):
            try:
                offset = int(cursor.split(":")[-1])
            except ValueError:
                offset = 0
        dataset = _build_dataset(context.email_address)
        messages = dataset.get(folder.provider_folder_id.upper(), [])
        page = messages[offset : offset + max(1, limit)]
        next_offset = offset + len(page)
        if next_offset >= len(messages):
            next_cursor = "mock:done"
            has_more = False
        else:
            next_cursor = f"mock:offset:{next_offset}"
            has_more = True
        return SyncPage(
            messages=page,
            next_cursor=next_cursor,
            has_more=has_more,
            uid_validity="mock-v1",
        )
