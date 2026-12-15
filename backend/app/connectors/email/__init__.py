"""Email connector interfaces and provider implementations."""

from app.connectors.email.base import (
    AccountContext,
    AttachmentInfo,
    AuthExpiredError,
    ConnectorError,
    EmailConnector,
    FolderInfo,
    PermanentError,
    RateLimitedError,
    RawMessage,
    SyncPage,
    TransientError,
    UnsupportedCapabilityError,
)

__all__ = [
    "AccountContext",
    "AttachmentInfo",
    "AuthExpiredError",
    "ConnectorError",
    "EmailConnector",
    "FolderInfo",
    "PermanentError",
    "RateLimitedError",
    "RawMessage",
    "SyncPage",
    "TransientError",
    "UnsupportedCapabilityError",
]
