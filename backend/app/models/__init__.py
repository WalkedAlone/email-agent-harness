"""SQLAlchemy models. Import all models here for Alembic discovery."""

from app.db.base import Base
from app.models.audit import AuditLog
from app.models.auth import BootstrapState, Invite, RefreshToken
from app.models.chat import ChatConversation, ChatFile, ChatMemory, ChatMessage
from app.models.contact import ContactGroup, ContactGroupMember, EmailContact
from app.models.email import (
    Attachment,
    EmailAccount,
    EmailMessage,
    EmailThread,
    MailboxFolder,
    SyncCursor,
)
from app.models.p2 import (
    AutomationRule,
    DraftAttachment,
    EmailDraft,
    ExtractedEvent,
    ExtractedTask,
    ModelCredential,
    Notification,
    OutboxItem,
    RuleRun,
    UserModelSetting,
)
from app.models.p3 import DataTombstone, DeletionJob, LegalHold
from app.models.retrieval import EmailEmbedding, SearchHistory
from app.models.system import SystemSetting
from app.models.triage import TriageExample
from app.models.usage import UsageLedger
from app.models.user import User

__all__ = [
    "Attachment",
    "AuditLog",
    "AutomationRule",
    "Base",
    "BootstrapState",
    "ChatConversation",
    "ChatFile",
    "ChatMemory",
    "ChatMessage",
    "ContactGroup",
    "ContactGroupMember",
    "DataTombstone",
    "DeletionJob",
    "DraftAttachment",
    "EmailAccount",
    "EmailContact",
    "EmailDraft",
    "EmailEmbedding",
    "EmailMessage",
    "EmailThread",
    "ExtractedEvent",
    "ExtractedTask",
    "Invite",
    "LegalHold",
    "MailboxFolder",
    "ModelCredential",
    "Notification",
    "OutboxItem",
    "RefreshToken",
    "RuleRun",
    "SearchHistory",
    "SyncCursor",
    "SystemSetting",
    "TriageExample",
    "UsageLedger",
    "User",
    "UserModelSetting",
]
