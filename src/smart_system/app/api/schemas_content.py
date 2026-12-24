"""HTTP request contracts for management, documents and QA endpoints (stage 4)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..domain.rules import MAX_DOCUMENT_CHARS, MAX_QUESTION_CHARS, MAX_TITLE_CHARS, ROSTER_MAX_ENTRIES


class AccountCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account: str = Field(min_length=1, max_length=64)
    role: Literal["student", "teacher", "admin"]
    display_name: str = Field(min_length=1, max_length=64)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    must_change_password: bool = True


class CourseCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    term: str = Field(min_length=1, max_length=40)
    visibility: Literal["enrolled", "public"] = "enrolled"


class CourseUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    term: str | None = Field(default=None, min_length=1, max_length=40)
    visibility: Literal["enrolled", "public"] | None = None


class MemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(min_length=1, max_length=64)
    relation: Literal["student", "teacher"]


class RosterImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    members: list[MemberIn] = Field(min_length=1, max_length=ROSTER_MAX_ENTRIES)


class DocumentCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=MAX_TITLE_CHARS)
    doc_type: Literal["md", "txt"]
    content: str = Field(min_length=1, max_length=MAX_DOCUMENT_CHARS)


class DocumentReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    # reason 必填/空白/超长由 DocumentEngine 统一校验并返回 422 rule=BR-18。
    reason: str = ""


class DocumentOfflineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # reason 必填/空白/超长由 DocumentEngine 统一校验并返回 422 rule=BR-18。
    reason: str = ""


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
