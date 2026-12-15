"""Application-level exceptions."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class AuthenticationError(AppError):
    def __init__(self, message: str = "Authentication failed.", code: str = "unauthorized") -> None:
        super().__init__(code, message, status_code=401)


class AuthorizationError(AppError):
    def __init__(self, message: str = "Not enough permissions.", code: str = "forbidden") -> None:
        super().__init__(code, message, status_code=403)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found.", code: str = "not_found") -> None:
        super().__init__(code, message, status_code=404)


class ConflictError(AppError):
    def __init__(self, message: str, code: str = "conflict") -> None:
        super().__init__(code, message, status_code=409)
