"""Generic application errors and the response contract.

Two failure channels are intentional:

* ``AppError`` is raised.  The transaction dependency rolls back and the HTTP
  layer renders the exception's ``status_code`` (400/401/403/404/409/422/429/
  500 by subclass).  Use it for pure refusals such as bad input, missing
  permission or a missing object.
* ``Result.failure`` is returned.  The transaction commits so side effects
  written before the rejection survive (for example an audit entry or a
  counter).  The HTTP layer maps it to ``status_code`` (409 by default).

Both produce the same failure envelope::

    {"ok": false, "error": {"code": "...", "message": "...", "rule": "...", "details": ...}}

Success responses use ``{"ok": true, "data": ..., "message": "..."}``.
"""

from __future__ import annotations

from typing import Any


class ConfigError(RuntimeError):
    """Invalid configuration; startup should stop immediately."""


class AppError(Exception):
    """Base class for expected application errors that roll back a transaction."""

    status_code = 400
    code = "BAD_REQUEST"
    default_message = "Request cannot be processed"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        rule: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.code = code or self.code
        self.rule = rule or ""
        self.details = details or {}
        super().__init__(self.message)

    def to_payload(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error": {
                "code": self.code,
                "message": self.message,
                "rule": self.rule,
                "details": self.details,
            },
        }


class ValidationFailed(AppError):
    status_code = 422
    code = "VALIDATION_ERROR"
    default_message = "Invalid input"


class Unauthenticated(AppError):
    status_code = 401
    code = "UNAUTHENTICATED"
    default_message = "Authentication required"


class Forbidden(AppError):
    status_code = 403
    code = "FORBIDDEN"
    default_message = "Permission denied"


class NotFound(AppError):
    status_code = 404
    code = "NOT_FOUND"
    default_message = "Object not found"


class Conflict(AppError):
    status_code = 409
    code = "CONFLICT"
    default_message = "Resource conflict"


class RuleViolation(AppError):
    status_code = 400
    code = "RULE_VIOLATION"
    default_message = "Business rule violated"


class RateLimited(AppError):
    status_code = 429
    code = "RATE_LIMITED"
    default_message = "Too many attempts; try again later"


class InternalError(AppError):
    status_code = 500
    code = "INTERNAL_ERROR"
    default_message = "Internal server error"


class ExportLimitExceeded(RuleViolation):
    code = "EXPORT_LIMIT_EXCEEDED"
    default_message = "Export exceeds the configured row limit"
