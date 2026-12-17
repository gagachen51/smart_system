"""Retrieval and question answering use cases (stage 4).

只用本地确定性检索（关键词覆盖率评分），不依赖外部模型/向量库；后续接入真实
索引或模型时替换端口实现即可。检索范围固定为「当前调用者可访问课程 + 已发布资料」。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ....core.errors import ValidationFailed
from ..content import fmt_ts
from ..rules import (
    CITATION_LIMIT,
    MAX_QUERY_CHARS,
    MAX_QUESTION_CHARS,
    TOP_K_DEFAULT,
    build_answer,
    effective_top_k,
    search_candidates,
    snippet_for,
)
from .access import require_course, require_profile, require_visible_course


def _hit_dict(hit: tuple[int, int, str, str, float]) -> dict[str, Any]:
    chunk_id, document_id, title, text, score = hit
    return {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "document_title": title,
        "snippet": snippet_for(text),
        "score": score,
    }


class QaEngine:
    repository: Any
    audit: Any
    clock: Any

    def _visible_course(self, account_id: str, course_id: int):
        profile = require_profile(self.repository, account_id)
        course = require_course(self.repository, course_id)
        require_visible_course(self.repository, account_id, profile, course)
        return profile, course

    def search(
        self, account_id: str, course_id: int, query: str, top_k: int | None = None
    ) -> dict[str, Any]:
        self._visible_course(account_id, course_id)
        cleaned = str(query or "").strip()
        if not cleaned:
            raise ValidationFailed("Query must not be empty")
        if len(cleaned) > MAX_QUERY_CHARS:
            raise ValidationFailed(f"Query must be at most {MAX_QUERY_CHARS} characters")
        limit = effective_top_k(top_k)
        candidates = self.repository.list_published_chunks(course_id)
        hits = search_candidates(cleaned, candidates, limit)
        return {
            "course_id": course_id,
            "query": cleaned,
            "top_k": limit,
            "hits": [_hit_dict(hit) for hit in hits],
        }

    def ask(
        self,
        account_id: str,
        *,
        course_id: int,
        question: str,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile, _course = self._visible_course(account_id, course_id)
        cleaned = str(question or "").strip()
        if not cleaned:
            raise ValidationFailed("Question must not be empty")
        if len(cleaned) > MAX_QUESTION_CHARS:
            raise ValidationFailed(f"Question must be at most {MAX_QUESTION_CHARS} characters")
        timestamp = now or self.clock.now()
        candidates = self.repository.list_published_chunks(course_id)
        hits = search_candidates(cleaned, candidates, TOP_K_DEFAULT)
        top_score = hits[0][4] if hits else 0.0
        answer, refused = build_answer(hits)
        record_id = self.repository.insert_qa_record(
            course_id=course_id,
            account_id=account_id,
            question=cleaned,
            answer=answer,
            refused=refused,
            score=top_score,
            created_at=timestamp,
        )
        citations: list[dict[str, Any]] = []
        if not refused:
            for rank, hit in enumerate(hits[:CITATION_LIMIT], start=1):
                chunk_id, document_id, title, text, score = hit
                snippet = snippet_for(text)
                self.repository.insert_qa_citation(
                    qa_id=record_id,
                    chunk_id=chunk_id,
                    document_id=document_id,
                    document_title=title,
                    snippet=snippet,
                    score=score,
                    rank=rank,
                )
                citations.append(
                    {
                        "chunk_id": chunk_id,
                        "document_id": document_id,
                        "document_title": title,
                        "snippet": snippet,
                        "score": score,
                    }
                )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="qa.ask",
            target_type="qa_record",
            target_id=str(record_id),
            details={
                "course_id": course_id,
                "refused": refused,
                "top_score": top_score,
                "citations": len(citations),
            },
            ip=ip,
            now=timestamp,
        )
        return {
            "id": record_id,
            "course_id": course_id,
            "question": cleaned,
            "answer": answer,
            "refused": refused,
            "score": top_score,
            "citations": citations,
            "created_at": fmt_ts(timestamp),
        }

    def history(self, account_id: str, course_id: int, limit: int = 20) -> dict[str, Any]:
        self._visible_course(account_id, course_id)
        if not 1 <= limit <= 50:
            raise ValidationFailed("History limit must be 1-50")
        records = self.repository.list_qa_records(account_id, course_id, limit)
        items: list[dict[str, Any]] = []
        for record in records:
            citations = [
                {
                    "chunk_id": citation.chunk_id,
                    "document_id": citation.document_id,
                    "document_title": citation.document_title,
                    "snippet": citation.snippet,
                    "score": citation.score,
                }
                for citation in self.repository.list_qa_citations(record.id)
            ]
            items.append(
                {
                    "id": record.id,
                    "course_id": record.course_id,
                    "question": record.question,
                    "answer": record.answer,
                    "refused": record.refused,
                    "score": record.score,
                    "created_at": fmt_ts(record.created_at),
                    "citations": citations,
                }
            )
        return {"records": items}
