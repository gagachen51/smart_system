"""Framework-free types shared by the domain layer and the HTTP layer.

``Result.failure`` is a structured business rejection.  It is returned
normally so that a caller can decide to commit or roll back already-written
side effects (for example an audit record).  ``AppError`` (see ``errors.py``)
is raised as an exception and therefore rolls the surrounding transaction
back.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Generic, Mapping, Protocol, TypeVar

T = TypeVar("T")


class Clock(Protocol):
    """Time source injected into use cases instead of calling ``datetime.now``."""

    def now(self) -> datetime:
        """Return the current local naive datetime."""


class SystemClock:
    """Default clock used by the runtime; tests replace it with a fixed clock."""

    def now(self) -> datetime:
        return datetime.now()


@dataclass(frozen=True, slots=True)
class Actor:
    """Authenticated principal passed to domain use cases.

    ``role`` is a generic string.  Business role values and profile data are
    supplied by the application's ``ActorResolver``.
    """

    id: str
    role: str = "user"
    display_name: str = ""
    attributes: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Result(Generic[T]):
    """Structured use-case result.

    Failure defaults to HTTP 409 when rendered by the HTTP layer.  A use case
    may choose another status code explicitly.
    """

    ok: bool
    data: T | None = None
    message: str = "OK"
    code: str = "OK"
    rule: str = ""
    status_code: int = 200

    @classmethod
    def success(cls, data: T | None = None, message: str = "OK", *, status_code: int = 200) -> "Result[T]":
        return cls(ok=True, data=data, message=message, code="OK", status_code=status_code)

    @classmethod
    def failure(
        cls,
        message: str,
        *,
        code: str = "RULE_REJECTED",
        rule: str = "",
        data: Any = None,
        status_code: int = 409,
    ) -> "Result[Any]":
        return cls(
            ok=False,
            data=data,
            message=message,
            code=code,
            rule=rule,
            status_code=status_code,
        )


@dataclass(slots=True)
class Page:
    """Uniform pagination envelope."""

    items: list[Any] = field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20

    def as_dict(self) -> dict[str, Any]:
        return {
            "items": self.items,
            "total": self.total,
            "page": self.page,
            "page_size": self.page_size,
        }
