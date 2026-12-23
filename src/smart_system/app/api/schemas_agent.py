"""Request contracts for settings providers, workspaces, timetable and chat."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ProviderCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    kind: Literal["chat", "embedding", "rerank"]
    provider_type: Literal["openai_compatible", "rerank_http"] = "openai_compatible"
    base_url: str = Field(min_length=8, max_length=500)
    api_key: str = Field(default="", max_length=500)
    model: str = Field(min_length=1, max_length=120)
    extra: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class ProviderUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    kind: Literal["chat", "embedding", "rerank"] | None = None
    provider_type: Literal["openai_compatible", "rerank_http"] | None = None
    base_url: str | None = Field(default=None, min_length=8, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)
    model: str | None = Field(default=None, min_length=1, max_length=120)
    extra: dict[str, Any] | None = None
    is_default: bool | None = None


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(default="", max_length=40)
    role: Literal["student", "teacher"] = "student"


class CustomCourseCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    code: str = Field(default="", max_length=40)
    term: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=300)
    content: str = Field(default="", max_length=100_000)


class CustomCourseUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    code: str | None = Field(default=None, max_length=40)
    term: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=300)
    content: str | None = Field(default=None, max_length=100_000)


class WorkspaceCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    course_ids: list[int] = Field(default_factory=list, max_length=50)
    custom_course_ids: list[int] = Field(default_factory=list, max_length=50)
    include_timetable: bool = True


class WorkspaceUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    course_ids: list[int] | None = Field(default=None, max_length=50)
    custom_course_ids: list[int] | None = Field(default=None, max_length=50)
    include_timetable: bool | None = None


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=60_000)


class TimetableIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_name: str = Field(min_length=1, max_length=80)
    weekday: int = Field(ge=1, le=7)
    start_period: int | None = Field(default=None, ge=1, le=16)
    end_period: int | None = Field(default=None, ge=1, le=16)
    start_time: str = Field(default="", max_length=10)
    end_time: str = Field(default="", max_length=10)
    location: str = Field(default="", max_length=80)
    teacher: str = Field(default="", max_length=60)
    weeks: str = Field(default="", max_length=60)
    note: str = Field(default="", max_length=200)


class ConversationCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: int
    title: str = Field(default="新对话", min_length=1, max_length=60)


class ConversationUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=60)
    workspace_id: int | None = None


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=2000)
    attachment_ids: list[int] = Field(default_factory=list, max_length=24)


class TimetableBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entries: list[TimetableIn] = Field(min_length=1, max_length=200)


class TimetableTextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=50_000)


class TermSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="本学期", min_length=1, max_length=40)
    start_date: str = Field(min_length=10, max_length=10)
    total_weeks: int = Field(default=20, ge=1, le=30)
    week_offset: int = Field(default=0, ge=-10, le=10)


class BellSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="默认作息", min_length=1, max_length=40)
    day_start: str = Field(default="08:00", min_length=4, max_length=5)
    class_minutes: int = Field(default=45, ge=25, le=180)
    break_minutes: int = Field(default=10, ge=0, le=60)
    lunch_after_period: int = Field(default=4, ge=0, le=16)
    lunch_minutes: int = Field(default=90, ge=0, le=300)
    periods_per_day: int = Field(default=12, ge=1, le=16)


class TimetableSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term: TermSettingsIn | None = None
    bell: BellSettingsIn | None = None


class OnboardingCompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["completed", "skipped"] = "completed"
