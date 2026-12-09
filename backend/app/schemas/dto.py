"""前后端共享 DTO（OpenAPI/Pydantic 契约的起点）。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChunkDTO(BaseModel):
    id: str
    doc_id: int
    seq: int
    chapter: str
    loc: str
    text: str
    text_len: int
    version: int


class CitationDTO(BaseModel):
    no: int = Field(ge=1, le=3)
    chunk_id: str
    doc_id: int
    doc_title: str
    chapter: str
    loc: str
    snippet: str
    score: float


class SearchHitDTO(ChunkDTO):
    doc_title: str
    doc_type: str
    score: float


class ErrorBody(BaseModel):
    code: str
    message: str
    rule: str | None = None
    request_id: str | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class QaStreamEvent(BaseModel):
    event: Literal["references", "delta", "done", "error"]
    data: dict[str, Any]
