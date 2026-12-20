"""SQLAlchemy models. Import all models here for Alembic discovery."""

from app.db.base import Base
from app.models.audit import AuditLog
from app.models.auth import BootstrapState, Invite, RefreshToken
from app.models.chat import ChatConversation, ChatMemory, ChatMessage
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
    "ChatMemory",
    "ChatMessage",
    "DataTombstone",
    "DeletionJob",
    "EmailAccount",
    "EmailDraft",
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
    "SyncCursor",
    "SystemSetting",
    "TriageExample",
    "UsageLedger",
    "User",
    "UserModelSetting",
]
