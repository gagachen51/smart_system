"""SQLite persistence for accounts, course roster, documents and question answering.

阶段 4 新增仓储，不改动既有 ``SqliteRepository`` 的课程读取方法。
所有方法都在调用者事务内运行，不提交、不开启事务。
"""

from __future__ import annotations

from datetime import datetime
from sqlite3 import Connection
from typing import Any

from ..domain.content import (
    Chunk,
    Document,
    DocumentStatus,
    ManagedAccount,
    MemberRow,
    QaCitationRecord,
    QaRecord,
    fmt_ts,
    parse_ts,
)
from ..domain.models import Course, Role, Visibility
from .repository import SqliteRepository
from .rag_repository import _RagRepository


class _ContentRepository:
    connection: Connection

    # ------------------------------------------------------------------
    # 账号 / 课程 / 名册
    # ------------------------------------------------------------------
    def list_accounts(self) -> list[ManagedAccount]:
        rows = self.connection.execute(
            """
            SELECT a.id AS account_id, a.status AS status, a.must_change_password AS mcp,
                   a.created_at AS created_at, p.role AS role, p.display_name AS display_name
            FROM core_accounts a
            LEFT JOIN account_profiles p ON p.account_id = a.id
            ORDER BY a.id
            """
        ).fetchall()
        return [
            ManagedAccount(
                account_id=row["account_id"],
                role=row["role"] or "unassigned",
                display_name=row["display_name"] or row["account_id"],
                status=row["status"],
                must_change_password=bool(row["mcp"]),
                created_at=parse_ts(row["created_at"]),
            )
            for row in rows
        ]

    def get_course(self, course_id: int) -> Course | None:
        row = self.connection.execute(
            "SELECT id, code, name, term, visibility FROM courses WHERE id = ?", (course_id,)
        ).fetchone()
        if row is None:
            return None
        return Course(
            row["id"], row["code"], row["name"], row["term"], Visibility(row["visibility"])
        )

    def get_course_by_code(self, code: str) -> Course | None:
        row = self.connection.execute(
            "SELECT id, code, name, term, visibility FROM courses WHERE code = ?", (code,)
        ).fetchone()
        if row is None:
            return None
        return Course(
            row["id"], row["code"], row["name"], row["term"], Visibility(row["visibility"])
        )

    def insert_course(self, code: str, name: str, term: str, visibility: str) -> Course:
        cursor = self.connection.execute(
            "INSERT INTO courses (code, name, term, visibility) VALUES (?, ?, ?, ?)",
            (code, name, term, visibility),
        )
        course_id = int(cursor.lastrowid)
        return Course(course_id, code, name, term, Visibility(visibility))

    def update_course(self, course: Course) -> None:
        self.connection.execute(
            "UPDATE courses SET name = ?, term = ?, visibility = ? WHERE id = ?",
            (course.name, course.term, course.visibility, course.id),
        )

    def list_members(self, course_id: int) -> list[MemberRow]:
        rows = self.connection.execute(
            """
            SELECT m.account_id AS account_id, m.relation AS relation,
                   p.display_name AS display_name, p.role AS role, a.status AS status
            FROM course_members m
            JOIN core_accounts a ON a.id = m.account_id
            LEFT JOIN account_profiles p ON p.account_id = m.account_id
            WHERE m.course_id = ?
            ORDER BY m.relation, m.account_id
            """,
            (course_id,),
        ).fetchall()
        return [
            MemberRow(
                account_id=row["account_id"],
                relation=row["relation"],
                display_name=row["display_name"] or row["account_id"],
                role=row["role"] or "unassigned",
                status=row["status"],
            )
            for row in rows
        ]

    def is_member(self, course_id: int, account_id: str, relation: str | Role) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM course_members WHERE course_id = ? AND account_id = ? AND relation = ?",
            (course_id, account_id, str(relation)),
        ).fetchone()
        return row is not None

    def add_member(self, course_id: int, account_id: str, relation: str) -> bool:
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO course_members (course_id, account_id, relation) VALUES (?, ?, ?)",
            (course_id, account_id, relation),
        )
        return cursor.rowcount == 1

    def remove_member(self, course_id: int, account_id: str, relation: str) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM course_members WHERE course_id = ? AND account_id = ? AND relation = ?",
            (course_id, account_id, relation),
        )
        return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # 课程资料
    # ------------------------------------------------------------------
    def _document_from_row(self, row) -> Document:
        return Document(
            id=row["id"],
            course_id=row["course_id"],
            title=row["title"],
            doc_type=row["doc_type"],
            status=DocumentStatus(row["status"]),
            content=row["content"],
            char_count=row["char_count"],
            uploader_id=row["uploader_id"],
            reason=row["reason"],
            retention_until=parse_ts(row["retention_until"]),
            created_at=parse_ts(row["created_at"]),
            updated_at=parse_ts(row["updated_at"]),
            published_at=parse_ts(row["published_at"]),
            file_name=row["file_name"] or "",
            mime=row["mime"] or "",
            file_size=int(row["file_size"] or 0),
        )

    def insert_document(self, document: Document) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO documents(
                course_id, title, doc_type, status, content, char_count,
                uploader_id, reason, retention_until, created_at, updated_at, published_at,
                file_name, mime, file_size
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document.course_id,
                document.title,
                document.doc_type,
                document.status.value,
                document.content,
                document.char_count,
                document.uploader_id,
                document.reason,
                fmt_ts(document.retention_until),
                fmt_ts(document.created_at),
                fmt_ts(document.updated_at),
                fmt_ts(document.published_at) if document.published_at else None,
                document.file_name,
                document.mime,
                int(document.file_size),
            ),
        )
        return int(cursor.lastrowid)

    def update_document(self, document: Document) -> None:
        self.connection.execute(
            """
            UPDATE documents SET
                title = ?, doc_type = ?, status = ?, content = ?, char_count = ?,
                reason = ?, retention_until = ?, updated_at = ?, published_at = ?,
                file_name = ?, mime = ?, file_size = ?
            WHERE id = ?
            """,
            (
                document.title,
                document.doc_type,
                document.status.value,
                document.content,
                document.char_count,
                document.reason,
                fmt_ts(document.retention_until),
                fmt_ts(document.updated_at),
                fmt_ts(document.published_at) if document.published_at else None,
                document.file_name,
                document.mime,
                int(document.file_size),
                document.id,
            ),
        )

    def save_document_file(self, document_id: int, content: bytes, now: datetime) -> None:
        self.connection.execute(
            """
            INSERT INTO document_files (document_id, content, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(document_id) DO UPDATE SET content = excluded.content, created_at = excluded.created_at
            """,
            (document_id, content, fmt_ts(now)),
        )

    def get_document_file(self, document_id: int) -> Any:
        return self.connection.execute(
            "SELECT document_id, content, created_at FROM document_files WHERE document_id = ?",
            (document_id,),
        ).fetchone()

    def delete_document_file(self, document_id: int) -> None:
        self.connection.execute("DELETE FROM document_files WHERE document_id = ?", (document_id,))

    def delete_document(self, document_id: int) -> bool:
        self.delete_chunks(document_id)
        cursor = self.connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return cursor.rowcount == 1

    def get_document(self, document_id: int) -> Document | None:
        row = self.connection.execute(
            "SELECT * FROM documents WHERE id = ?", (document_id,)
        ).fetchone()
        return self._document_from_row(row) if row is not None else None

    def list_documents(self, course_id: int) -> list[Document]:
        rows = self.connection.execute(
            "SELECT * FROM documents WHERE course_id = ? ORDER BY id", (course_id,)
        ).fetchall()
        return [self._document_from_row(row) for row in rows]

    def delete_chunks(self, document_id: int) -> None:
        rows = self.connection.execute(
            "SELECT id FROM chunks WHERE document_id = ?", (document_id,)
        ).fetchall()
        chunk_ids = [int(row["id"]) for row in rows]
        self.connection.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
        if chunk_ids:
            # Drop vector index bookkeeping for the removed chunks, otherwise SQLite may reuse
            # the same chunk ids later and stale (signature, dim) rows would corrupt retrieval.
            placeholders = ",".join("?" for _ in chunk_ids)
            self.connection.execute(
                f"DELETE FROM embedding_index WHERE source_type = 'document' AND source_id IN ({placeholders})",
                chunk_ids,
            )

    def insert_chunk(self, document_id: int, seq: int, text: str, char_count: int) -> int:
        cursor = self.connection.execute(
            "INSERT INTO chunks (document_id, seq, text, char_count) VALUES (?, ?, ?, ?)",
            (document_id, seq, text, char_count),
        )
        return int(cursor.lastrowid)

    def list_chunks(self, document_id: int) -> list[Chunk]:
        rows = self.connection.execute(
            "SELECT id, document_id, seq, text, char_count FROM chunks WHERE document_id = ? ORDER BY seq",
            (document_id,),
        ).fetchall()
        return [
            Chunk(row["id"], row["document_id"], row["seq"], row["text"], row["char_count"])
            for row in rows
        ]

    def count_chunks(self, document_id: int) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) AS c FROM chunks WHERE document_id = ?", (document_id,)
        ).fetchone()
        return int(row["c"])

    def list_published_chunks(self, course_id: int) -> list[tuple[int, int, str, str]]:
        """BR-16: only published documents of the course are searchable."""

        rows = self.connection.execute(
            """
            SELECT c.id AS chunk_id, c.document_id AS document_id, d.title AS title, c.text AS text
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.course_id = ? AND d.status = 'published'
            ORDER BY c.id
            """,
            (course_id,),
        ).fetchall()
        return [
            (int(row["chunk_id"]), int(row["document_id"]), row["title"], row["text"])
            for row in rows
        ]

    def list_expired_document_ids(self, now: datetime) -> list[int]:
        rows = self.connection.execute(
            "SELECT id FROM documents WHERE retention_until <= ? ORDER BY id",
            (fmt_ts(now),),
        ).fetchall()
        return [int(row["id"]) for row in rows]

    # ------------------------------------------------------------------
    # 问答记录
    # ------------------------------------------------------------------
    def insert_qa_record(
        self,
        *,
        course_id: int,
        account_id: str,
        question: str,
        answer: str,
        refused: bool,
        score: float,
        created_at: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO qa_records (
                course_id, account_id, question, answer, refused, score, created_at, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                course_id,
                account_id,
                question,
                answer,
                1 if refused else 0,
                float(score),
                fmt_ts(created_at),
                "refused" if refused else "answered",
            ),
        )
        return int(cursor.lastrowid)

    def insert_qa_citation(
        self,
        *,
        qa_id: int,
        chunk_id: int,
        document_id: int,
        document_title: str,
        snippet: str,
        score: float,
        rank: int,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO qa_citations (qa_id, chunk_id, document_id, document_title, snippet, score, rank)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (qa_id, chunk_id, document_id, document_title, snippet, float(score), rank),
        )

    def list_qa_records(self, account_id: str, course_id: int, limit: int) -> list[QaRecord]:
        rows = self.connection.execute(
            """
            SELECT id, course_id, account_id, question, answer, refused, score, created_at
            FROM qa_records
            WHERE account_id = ? AND course_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (account_id, course_id, limit),
        ).fetchall()
        return [
            QaRecord(
                id=row["id"],
                course_id=row["course_id"],
                account_id=row["account_id"],
                question=row["question"],
                answer=row["answer"],
                refused=bool(row["refused"]),
                score=float(row["score"]),
                created_at=parse_ts(row["created_at"]),
            )
            for row in rows
        ]

    def list_qa_citations(self, qa_id: int) -> list[QaCitationRecord]:
        rows = self.connection.execute(
            """
            SELECT id, qa_id, chunk_id, document_id, document_title, snippet, score, rank
            FROM qa_citations WHERE qa_id = ? ORDER BY rank, id
            """,
            (qa_id,),
        ).fetchall()
        return [
            QaCitationRecord(
                id=row["id"],
                qa_id=row["qa_id"],
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                document_title=row["document_title"],
                snippet=row["snippet"],
                score=float(row["score"]),
                rank=int(row["rank"]),
            )
            for row in rows
        ]


class AppRepository(SqliteRepository, _ContentRepository, _RagRepository):
    """既有课程仓储 + 阶段 4 内容仓储 + Agent/RAG 仓储；不改变既有方法行为。"""
