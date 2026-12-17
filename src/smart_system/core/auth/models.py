"""Minimal authentication models.

The kernel account deliberately stores only authentication data.  Business
roles and profile fields live in application tables and are attached by an
``ActorResolver``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from ..types import Actor


@dataclass(slots=True)
class Account:
    id: str
    password_hash: str
    status: str = "active"
    must_change_password: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "status": self.status,
            "must_change_password": self.must_change_password,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
        }


@dataclass(slots=True)
class AuthSession:
    account: Account
    token_hash: str
    csrf_token: str
    expires_at: datetime
    last_seen_at: datetime


class ActorResolver(Protocol):
    """Attach business role/profile data to a kernel account."""

    def __call__(self, account: Account) -> Actor: ...


def default_actor_resolver(account: Account) -> Actor:
    return Actor(id=account.id, role="user", display_name=account.id)
