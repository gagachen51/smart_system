"""SQLite persistence for workspaces, conversations, timetable and model providers."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ..domain.content import fmt_ts


class _RagRepository:
    connection: Any

    # ------------------------------------------------------------------
    # Model providers
    # ------------------------------------------------------------------
    def list_providers(self, owner_id: str) -> list[Any]:
        return self.connection.execute(
            """
            SELECT id, owner_id, name, kind, provider_type, base_url, api_key_enc, model,
                   extra_json, is_default, created_at, updated_at
            FROM model_providers WHERE owner_id = ? ORDER BY kind, is_default DESC, id
            """,
            (owner_id,),
        ).fetchall()

    def get_provider(self, provider_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM model_providers WHERE id = ?", (provider_id,)
        ).fetchone()

    def default_provider(self, owner_id: str, kind: str) -> Any:
        return self.connection.execute(
            """
            SELECT * FROM model_providers
            WHERE owner_id = ? AND kind = ?
            ORDER BY is_default DESC, id DESC LIMIT 1
            """,
            (owner_id, kind),
        ).fetchone()

    def clear_default_providers(self, owner_id: str, kind: str, *, exclude_id: int | None = None) -> None:
        if exclude_id is None:
            self.connection.execute(
                "UPDATE model_providers SET is_default = 0 WHERE owner_id = ? AND kind = ?",
                (owner_id, kind),
            )
        else:
            self.connection.execute(
                "UPDATE model_providers SET is_default = 0 WHERE owner_id = ? AND kind = ? AND id != ?",
                (owner_id, kind, exclude_id),
            )

    def insert_provider(
        self,
        owner_id: str,
        *,
        name: str,
        kind: str,
        provider_type: str,
        base_url: str,
        api_key_enc: str,
        model: str,
        extra_json: str,
        is_default: bool,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO model_providers (
                owner_id, name, kind, provider_type, base_url, api_key_enc, model,
                extra_json, is_default, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                owner_id,
                name,
                kind,
                provider_type,
                base_url,
                api_key_enc,
                model,
                extra_json,
                1 if is_default else 0,
                fmt_ts(now),
                fmt_ts(now),
            ),
        )
        return int(cursor.lastrowid)

    def update_provider(self, provider_id: int, fields: dict[str, Any], now: datetime) -> None:
        allowed = {"name", "kind", "provider_type", "base_url", "api_key_enc", "model", "extra_json", "is_default"}
        sets = []
        values = []
        for key, value in fields.items():
            if key in allowed:
                sets.append(f"{key} = ?")
                values.append(1 if key == "is_default" and value else value)
        if not sets:
            return
        sets.append("updated_at = ?")
        values.append(fmt_ts(now))
        values.append(provider_id)
        self.connection.execute(f"UPDATE model_providers SET {', '.join(sets)} WHERE id = ?", values)

    def delete_provider(self, provider_id: int) -> bool:
        cursor = self.connection.execute("DELETE FROM model_providers WHERE id = ?", (provider_id,))
        return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # Workspaces
    # ------------------------------------------------------------------
    def list_workspaces(self, account_id: str) -> list[Any]:
        return self.connection.execute(
            """
            SELECT id, account_id, name, include_timetable, created_at, updated_at
            FROM workspaces WHERE account_id = ? ORDER BY created_at, id
            """,
            (account_id,),
        ).fetchall()

    def get_workspace(self, workspace_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM workspaces WHERE id = ?", (workspace_id,)
        ).fetchone()

    def insert_workspace(
        self, account_id: str, *, name: str, include_timetable: bool, now: datetime
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO workspaces (account_id, name, include_timetable, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (account_id, name, 1 if include_timetable else 0, fmt_ts(now), fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def update_workspace(
        self, workspace_id: int, *, name: str, include_timetable: bool, now: datetime
    ) -> None:
        self.connection.execute(
            "UPDATE workspaces SET name = ?, include_timetable = ?, updated_at = ? WHERE id = ?",
            (name, 1 if include_timetable else 0, fmt_ts(now), workspace_id),
        )

    def delete_workspace(self, workspace_id: int) -> bool:
        cursor = self.connection.execute("DELETE FROM workspaces WHERE id = ?", (workspace_id,))
        return cursor.rowcount == 1

    def set_workspace_courses(self, workspace_id: int, course_ids: list[int]) -> None:
        self.connection.execute("DELETE FROM workspace_courses WHERE workspace_id = ?", (workspace_id,))
        for course_id in course_ids:
            self.connection.execute(
                "INSERT OR IGNORE INTO workspace_courses (workspace_id, course_id) VALUES (?, ?)",
                (workspace_id, course_id),
            )

    def workspace_course_ids(self, workspace_id: int) -> list[int]:
        rows = self.connection.execute(
            "SELECT course_id FROM workspace_courses WHERE workspace_id = ? ORDER BY course_id",
            (workspace_id,),
        ).fetchall()
        return [int(row["course_id"]) for row in rows]

    def workspace_courses(self, workspace_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT c.id, c.code, c.name, c.term, c.visibility
            FROM workspace_courses wc JOIN courses c ON c.id = wc.course_id
            WHERE wc.workspace_id = ? ORDER BY c.code
            """,
            (workspace_id,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Workspace notes (personal materials)
    # ------------------------------------------------------------------
    def list_notes(self, workspace_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT id, workspace_id, account_id, title, content, created_at, updated_at
            FROM workspace_notes WHERE workspace_id = ? ORDER BY updated_at DESC, id DESC
            """,
            (workspace_id,),
        ).fetchall()

    def get_note(self, note_id: int) -> Any:
        return self.connection.execute("SELECT * FROM workspace_notes WHERE id = ?", (note_id,)).fetchone()

    def insert_note(
        self, workspace_id: int, account_id: str, *, title: str, content: str, now: datetime
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO workspace_notes (workspace_id, account_id, title, content, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (workspace_id, account_id, title, content, fmt_ts(now), fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def update_note(self, note_id: int, *, title: str, content: str, now: datetime) -> None:
        self.connection.execute(
            "UPDATE workspace_notes SET title = ?, content = ?, updated_at = ? WHERE id = ?",
            (title, content, fmt_ts(now), note_id),
        )

    def delete_note(self, note_id: int) -> bool:
        cursor = self.connection.execute("DELETE FROM workspace_notes WHERE id = ?", (note_id,))
        return cursor.rowcount == 1

    def delete_note_chunks(self, note_id: int) -> None:
        self.connection.execute("DELETE FROM note_chunks WHERE note_id = ?", (note_id,))

    def insert_note_chunk(
        self, note_id: int, workspace_id: int, seq: int, text: str, char_count: int
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO note_chunks (note_id, workspace_id, seq, text, char_count)
            VALUES (?, ?, ?, ?, ?)
            """,
            (note_id, workspace_id, seq, text, char_count),
        )
        return int(cursor.lastrowid)

    def list_note_chunks(self, note_id: int) -> list[Any]:
        return self.connection.execute(
            "SELECT id, note_id, workspace_id, seq, text, char_count FROM note_chunks WHERE note_id = ? ORDER BY seq",
            (note_id,),
        ).fetchall()

    def list_workspace_note_chunks(self, workspace_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT nc.id AS note_chunk_id, nc.note_id AS note_id, n.title AS title, nc.text AS text
            FROM note_chunks nc JOIN workspace_notes n ON n.id = nc.note_id
            WHERE nc.workspace_id = ? ORDER BY nc.id
            """,
            (workspace_id,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Embedding index bookkeeping (vectors themselves live in Qdrant)
    # ------------------------------------------------------------------
    def embedding_states(self, source_type: str, ids: list[int]) -> dict[int, tuple[str, int]]:
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        rows = self.connection.execute(
            f"SELECT source_id, signature, dim FROM embedding_index WHERE source_type = ? AND source_id IN ({placeholders})",
            [source_type, *ids],
        ).fetchall()
        return {int(row["source_id"]): (row["signature"], int(row["dim"])) for row in rows}

    def upsert_embedding_index(
        self, source_type: str, source_id: int, signature: str, dim: int, now: datetime
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO embedding_index (source_type, source_id, signature, dim, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_type, source_id) DO UPDATE SET
                signature = excluded.signature, dim = excluded.dim, updated_at = excluded.updated_at
            """,
            (source_type, source_id, signature, int(dim), fmt_ts(now)),
        )

    def list_published_chunks_for_courses(self, course_ids: list[int]) -> list[Any]:
        if not course_ids:
            return []
        placeholders = ",".join("?" for _ in course_ids)
        return self.connection.execute(
            f"""
            SELECT c.id AS chunk_id, c.document_id AS document_id, d.course_id AS course_id,
                   co.name AS course_name, d.title AS title, c.text AS text
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            JOIN courses co ON co.id = d.course_id
            WHERE d.status = 'published' AND d.course_id IN ({placeholders})
            ORDER BY c.id
            """,
            course_ids,
        ).fetchall()

    # ------------------------------------------------------------------
    # Conversations and messages
    # ------------------------------------------------------------------
    def list_conversations(self, account_id: str, workspace_id: int | None = None) -> list[Any]:
        if workspace_id is None:
            return self.connection.execute(
                """
                SELECT id, workspace_id, account_id, title, created_at, updated_at
                FROM conversations WHERE account_id = ? ORDER BY updated_at DESC, id DESC
                """,
                (account_id,),
            ).fetchall()
        return self.connection.execute(
            """
            SELECT id, workspace_id, account_id, title, created_at, updated_at
            FROM conversations WHERE account_id = ? AND workspace_id = ? ORDER BY updated_at DESC, id DESC
            """,
            (account_id, workspace_id),
        ).fetchall()

    def get_conversation(self, conversation_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()

    def insert_conversation(
        self, workspace_id: int, account_id: str, title: str, now: datetime
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO conversations (workspace_id, account_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (workspace_id, account_id, title, fmt_ts(now), fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def update_conversation(
        self,
        conversation_id: int,
        *,
        title: str | None = None,
        workspace_id: int | None = None,
        now: datetime | None = None,
    ) -> None:
        sets = []
        values: list[Any] = []
        if title is not None:
            sets.append("title = ?")
            values.append(title)
        if workspace_id is not None:
            sets.append("workspace_id = ?")
            values.append(workspace_id)
        if now is not None:
            sets.append("updated_at = ?")
            values.append(fmt_ts(now))
        if not sets:
            return
        values.append(conversation_id)
        self.connection.execute(f"UPDATE conversations SET {', '.join(sets)} WHERE id = ?", values)

    def delete_conversation(self, conversation_id: int) -> bool:
        cursor = self.connection.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        return cursor.rowcount == 1

    def insert_message(
        self,
        conversation_id: int,
        *,
        role: str,
        content: str,
        mode: str = "",
        meta: dict[str, Any] | None = None,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO messages (conversation_id, role, content, mode, meta_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (conversation_id, role, content, mode, json.dumps(meta or {}, ensure_ascii=False), fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def list_messages(self, conversation_id: int, limit: int = 100) -> list[Any]:
        rows = self.connection.execute(
            """
            SELECT id, conversation_id, role, content, mode, meta_json, created_at
            FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT ?
            """,
            (conversation_id, limit),
        ).fetchall()
        return list(reversed(rows))

    def list_recent_messages(self, conversation_id: int, limit: int = 10) -> list[Any]:
        return self.list_messages(conversation_id, limit)

    def delete_messages_after(self, conversation_id: int, message_id: int) -> None:
        self.connection.execute(
            "DELETE FROM messages WHERE conversation_id = ? AND id >= ?", (conversation_id, message_id)
        )

    def insert_message_citation(
        self,
        message_id: int,
        *,
        chunk_id: int | None,
        note_chunk_id: int | None,
        custom_chunk_id: int | None = None,
        attachment_chunk_id: int | None = None,
        document_id: int | None,
        course_id: int | None,
        course_name: str,
        source_type: str,
        document_title: str,
        snippet: str,
        score: float,
        rank: int,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO message_citations (
                message_id, chunk_id, note_chunk_id, custom_chunk_id, attachment_chunk_id, document_id,
                course_id, course_name, source_type, document_title, snippet, score, rank
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                chunk_id,
                note_chunk_id,
                custom_chunk_id,
                attachment_chunk_id,
                document_id,
                course_id,
                course_name,
                source_type,
                document_title,
                snippet,
                float(score),
                rank,
            ),
        )

    def list_message_citations(self, message_id: int) -> list[Any]:
        return self.connection.execute(
            "SELECT * FROM message_citations WHERE message_id = ? ORDER BY rank, id",
            (message_id,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Conversation attachments (chat file uploads)
    # ------------------------------------------------------------------
    def list_conversation_attachments(self, conversation_id: int) -> list[Any]:
        return self.connection.execute(
            "SELECT * FROM conversation_attachments WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()

    def get_attachment(self, attachment_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM conversation_attachments WHERE id = ?", (attachment_id,)
        ).fetchone()

    def count_conversation_attachments(self, conversation_id: int) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) AS total FROM conversation_attachments WHERE conversation_id = ?",
            (conversation_id,),
        ).fetchone()
        return int(row["total"] if row is not None else 0)

    def insert_attachment(
        self,
        account_id: str,
        conversation_id: int,
        *,
        filename: str,
        kind: str,
        mime: str,
        size: int,
        status: str,
        text_chars: int,
        chunk_count: int,
        error: str,
        detail_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO conversation_attachments (
                account_id, conversation_id, filename, kind, mime, size, status,
                text_chars, chunk_count, error, detail_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                conversation_id,
                filename,
                kind,
                mime,
                int(size),
                status,
                int(text_chars),
                int(chunk_count),
                error or "",
                detail_json or "{}",
                fmt_ts(now),
            ),
        )
        return int(cursor.lastrowid)

    def insert_attachment_chunk(
        self,
        attachment_id: int,
        account_id: str,
        conversation_id: int,
        chunk_index: int,
        text: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO attachment_chunks (attachment_id, account_id, conversation_id, chunk_index, text, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (attachment_id, account_id, conversation_id, chunk_index, text, fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def list_attachment_chunk_ids(self, attachment_id: int) -> list[int]:
        rows = self.connection.execute(
            "SELECT id FROM attachment_chunks WHERE attachment_id = ? ORDER BY id", (attachment_id,)
        ).fetchall()
        return [int(row["id"]) for row in rows]

    def delete_attachment(self, attachment_id: int) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM conversation_attachments WHERE id = ?", (attachment_id,)
        )
        return cursor.rowcount == 1

    def list_conversation_attachment_chunks(self, conversation_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT ac.id AS attachment_chunk_id, ac.attachment_id AS attachment_id,
                   ac.chunk_index AS chunk_index, ac.text AS text,
                   ca.filename AS filename, ca.kind AS kind
            FROM attachment_chunks ac
            JOIN conversation_attachments ca ON ca.id = ac.attachment_id
            WHERE ac.conversation_id = ?
            ORDER BY ac.id
            """,
            (conversation_id,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Timetable
    # ------------------------------------------------------------------
    def list_timetable(self, account_id: str) -> list[Any]:
        return self.connection.execute(
            """
            SELECT * FROM timetable_entries WHERE account_id = ?
            ORDER BY weekday, COALESCE(start_period, 99), COALESCE(start_time, ''), id
            """,
            (account_id,),
        ).fetchall()

    def get_timetable_entry(self, entry_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM timetable_entries WHERE id = ?", (entry_id,)
        ).fetchone()

    def insert_timetable_entry(self, account_id: str, data: dict[str, Any], now: datetime) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO timetable_entries (
                account_id, course_name, weekday, start_period, end_period,
                start_time, end_time, location, teacher, weeks, note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                data["course_name"],
                data["weekday"],
                data.get("start_period"),
                data.get("end_period"),
                data.get("start_time", ""),
                data.get("end_time", ""),
                data.get("location", ""),
                data.get("teacher", ""),
                data.get("weeks", ""),
                data.get("note", ""),
                fmt_ts(now),
                fmt_ts(now),
            ),
        )
        return int(cursor.lastrowid)

    def update_timetable_entry(self, entry_id: int, data: dict[str, Any], now: datetime) -> None:
        self.connection.execute(
            """
            UPDATE timetable_entries SET
                course_name = ?, weekday = ?, start_period = ?, end_period = ?,
                start_time = ?, end_time = ?, location = ?, teacher = ?, weeks = ?,
                note = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                data["course_name"],
                data["weekday"],
                data.get("start_period"),
                data.get("end_period"),
                data.get("start_time", ""),
                data.get("end_time", ""),
                data.get("location", ""),
                data.get("teacher", ""),
                data.get("weeks", ""),
                data.get("note", ""),
                fmt_ts(now),
                entry_id,
            ),
        )

    def delete_timetable_entry(self, entry_id: int) -> bool:
        cursor = self.connection.execute("DELETE FROM timetable_entries WHERE id = ?", (entry_id,))
        return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # User-created courses ("我的课程库")
    # ------------------------------------------------------------------
    def list_user_courses(self, account_id: str) -> list[Any]:
        return self.connection.execute(
            "SELECT * FROM user_courses WHERE account_id = ? ORDER BY updated_at DESC, id DESC",
            (account_id,),
        ).fetchall()

    def get_user_course(self, user_course_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM user_courses WHERE id = ?", (user_course_id,)
        ).fetchone()

    def insert_user_course(
        self,
        account_id: str,
        *,
        name: str,
        code: str,
        term: str,
        description: str,
        content: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO user_courses (
                account_id, name, code, term, description, content, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (account_id, name, code, term, description, content, fmt_ts(now), fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def update_user_course(
        self,
        user_course_id: int,
        *,
        name: str,
        code: str,
        term: str,
        description: str,
        content: str,
        now: datetime,
    ) -> None:
        self.connection.execute(
            """
            UPDATE user_courses
            SET name = ?, code = ?, term = ?, description = ?, content = ?, updated_at = ?
            WHERE id = ?
            """,
            (name, code, term, description, content, fmt_ts(now), user_course_id),
        )

    def delete_user_course(self, user_course_id: int) -> bool:
        cursor = self.connection.execute("DELETE FROM user_courses WHERE id = ?", (user_course_id,))
        return cursor.rowcount == 1

    def delete_user_course_chunks(self, user_course_id: int) -> list[int]:
        rows = self.connection.execute(
            "SELECT id FROM user_course_chunks WHERE user_course_id = ?", (user_course_id,)
        ).fetchall()
        self.connection.execute(
            "DELETE FROM user_course_chunks WHERE user_course_id = ?", (user_course_id,)
        )
        return [int(row["id"]) for row in rows]

    def insert_user_course_chunk(
        self, user_course_id: int, seq: int, text: str, char_count: int
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO user_course_chunks (user_course_id, seq, text, char_count)
            VALUES (?, ?, ?, ?)
            """,
            (user_course_id, seq, text, char_count),
        )
        return int(cursor.lastrowid)

    def list_user_course_chunks(self, user_course_id: int) -> list[Any]:
        return self.connection.execute(
            "SELECT id, user_course_id, seq, text, char_count FROM user_course_chunks "
            "WHERE user_course_id = ? ORDER BY seq",
            (user_course_id,),
        ).fetchall()

    def delete_embedding_index(self, source_type: str, source_ids: list[int]) -> None:
        if not source_ids:
            return
        placeholders = ",".join("?" for _ in source_ids)
        self.connection.execute(
            f"DELETE FROM embedding_index WHERE source_type = ? AND source_id IN ({placeholders})",
            [source_type, *source_ids],
        )

    # ------------------------------------------------------------------
    # Agent (workspace) <-> custom courses
    # ------------------------------------------------------------------
    def set_workspace_custom_courses(self, workspace_id: int, user_course_ids: list[int]) -> None:
        self.connection.execute(
            "DELETE FROM workspace_custom_courses WHERE workspace_id = ?", (workspace_id,)
        )
        for user_course_id in user_course_ids:
            self.connection.execute(
                "INSERT OR IGNORE INTO workspace_custom_courses (workspace_id, user_course_id) "
                "VALUES (?, ?)",
                (workspace_id, user_course_id),
            )

    def workspace_custom_course_ids(self, workspace_id: int) -> list[int]:
        rows = self.connection.execute(
            "SELECT user_course_id FROM workspace_custom_courses WHERE workspace_id = ? "
            "ORDER BY user_course_id",
            (workspace_id,),
        ).fetchall()
        return [int(row["user_course_id"]) for row in rows]

    def workspace_custom_courses(self, workspace_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT uc.*
            FROM workspace_custom_courses wcc
            JOIN user_courses uc ON uc.id = wcc.user_course_id
            WHERE wcc.workspace_id = ?
            ORDER BY uc.name, uc.id
            """,
            (workspace_id,),
        ).fetchall()

    def list_workspace_custom_chunks(self, workspace_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT ucc.id AS custom_chunk_id, ucc.user_course_id AS user_course_id,
                   uc.name AS course_name, uc.name AS title, ucc.text AS text
            FROM workspace_custom_courses wcc
            JOIN user_courses uc ON uc.id = wcc.user_course_id
            JOIN user_course_chunks ucc ON ucc.user_course_id = uc.id
            WHERE wcc.workspace_id = ?
            ORDER BY ucc.id
            """,
            (workspace_id,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Academic term (calendar) and bell schedule (作息时间)
    # ------------------------------------------------------------------
    def get_academic_term(self, account_id: str) -> Any:
        return self.connection.execute(
            "SELECT * FROM academic_terms WHERE account_id = ?", (account_id,)
        ).fetchone()

    def upsert_academic_term(
        self,
        account_id: str,
        *,
        name: str,
        start_date: str,
        total_weeks: int,
        week_offset: int,
        now: datetime,
    ) -> Any:
        self.connection.execute(
            """
            INSERT INTO academic_terms (
                account_id, name, start_date, total_weeks, week_offset, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                name = excluded.name,
                start_date = excluded.start_date,
                total_weeks = excluded.total_weeks,
                week_offset = excluded.week_offset,
                updated_at = excluded.updated_at
            """,
            (
                account_id,
                name,
                start_date,
                int(total_weeks),
                int(week_offset),
                fmt_ts(now),
                fmt_ts(now),
            ),
        )
        return self.get_academic_term(account_id)

    def get_bell_schedule(self, account_id: str) -> Any:
        return self.connection.execute(
            "SELECT * FROM bell_schedules WHERE account_id = ?", (account_id,)
        ).fetchone()

    def upsert_bell_schedule(
        self,
        account_id: str,
        *,
        name: str,
        day_start: str,
        class_minutes: int,
        break_minutes: int,
        lunch_after_period: int,
        lunch_minutes: int,
        periods_per_day: int,
        periods_json: str,
        now: datetime,
    ) -> Any:
        self.connection.execute(
            """
            INSERT INTO bell_schedules (
                account_id, name, day_start, class_minutes, break_minutes,
                lunch_after_period, lunch_minutes, periods_per_day, periods_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                name = excluded.name,
                day_start = excluded.day_start,
                class_minutes = excluded.class_minutes,
                break_minutes = excluded.break_minutes,
                lunch_after_period = excluded.lunch_after_period,
                lunch_minutes = excluded.lunch_minutes,
                periods_per_day = excluded.periods_per_day,
                periods_json = excluded.periods_json,
                updated_at = excluded.updated_at
            """,
            (
                account_id,
                name,
                day_start,
                int(class_minutes),
                int(break_minutes),
                int(lunch_after_period),
                int(lunch_minutes),
                int(periods_per_day),
                periods_json,
                fmt_ts(now),
                fmt_ts(now),
            ),
        )
        return self.get_bell_schedule(account_id)

    # ------------------------------------------------------------------
    # Onboarding tour state
    # ------------------------------------------------------------------
    def get_tour_state(self, account_id: str) -> Any:
        return self.connection.execute(
            "SELECT tour_completed_version, tour_completed_at FROM account_profiles WHERE account_id = ?",
            (account_id,),
        ).fetchone()

    def set_tour_completed(self, account_id: str, version: int, now: datetime) -> None:
        self.connection.execute(
            """
            UPDATE account_profiles
            SET tour_completed_version = ?, tour_completed_at = ?, updated_at = ?
            WHERE account_id = ?
            """,
            (int(version), fmt_ts(now), fmt_ts(now), account_id),
        )

    # ------------------------------------------------------------------
    # Operations console (admin) queries
    # ------------------------------------------------------------------
    def admin_overview_counts(self) -> dict[str, int]:
        def count(table: str, where: str = "") -> int:
            row = self.connection.execute(f"SELECT COUNT(*) AS c FROM {table} {where}").fetchone()
            return int(row["c"])

        return {
            "accounts": count("core_accounts"),
            "active_accounts": count("core_accounts", "WHERE status = 'active'"),
            "disabled_accounts": count("core_accounts", "WHERE status = 'disabled'"),
            "students": count("account_profiles", "WHERE role = 'student'"),
            "teachers": count("account_profiles", "WHERE role = 'teacher'"),
            "admins": count("account_profiles", "WHERE role = 'admin'"),
            "courses": count("courses"),
            "published_documents": count("documents", "WHERE status = 'published'"),
            "documents": count("documents"),
            "custom_courses": count("user_courses"),
            "workspaces": count("workspaces"),
            "conversations": count("conversations"),
            "messages": count("messages"),
            "timetable_entries": count("timetable_entries"),
            "model_providers": count("model_providers"),
            "audit_events": count("audit_logs"),
        }

    def admin_accounts_with_activity(self) -> list[Any]:
        return self.connection.execute(
            """
            SELECT a.id AS account_id, a.status AS status, a.must_change_password AS mcp,
                   a.created_at AS created_at, a.updated_at AS updated_at,
                   p.role AS role, p.display_name AS display_name,
                   (SELECT COUNT(*) FROM workspaces w WHERE w.account_id = a.id) AS workspaces,
                   (SELECT COUNT(*) FROM conversations c WHERE c.account_id = a.id) AS conversations,
                   (SELECT COUNT(*) FROM messages m
                      JOIN conversations c2 ON c2.id = m.conversation_id
                     WHERE c2.account_id = a.id) AS messages,
                   (SELECT COUNT(*) FROM user_courses uc WHERE uc.account_id = a.id) AS custom_courses
            FROM core_accounts a
            LEFT JOIN account_profiles p ON p.account_id = a.id
            ORDER BY a.created_at, a.id
            """
        ).fetchall()

    def admin_audit_events(self, *, limit: int = 60, query: str = "") -> list[Any]:
        sql = (
            "SELECT id, actor_id, actor_role, action, target_type, target_id, result, "
            "details_json, ip, created_at FROM audit_logs"
        )
        params: list[Any] = []
        cleaned = str(query or "").strip()
        if cleaned:
            sql += " WHERE actor_id LIKE ? OR action LIKE ? OR target_id LIKE ? OR actor_role LIKE ?"
            like = f"%{cleaned}%"
            params.extend([like, like, like, like])
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(int(limit))
        return self.connection.execute(sql, params).fetchall()

    # ------------------------------------------------------------------
    # Operations console: knowledge base, model providers, system info
    # ------------------------------------------------------------------
    def admin_knowledge_snapshot(self) -> dict[str, Any]:
        def scalar(sql: str, params: tuple[Any, ...] = ()) -> int:
            row = self.connection.execute(sql, params).fetchone()
            return int(row[0]) if row else 0

        statuses = {
            row["status"]: int(row["c"])
            for row in self.connection.execute(
                "SELECT status, COUNT(*) AS c FROM documents GROUP BY status"
            )
        }
        courses = [
            {
                "id": int(row["id"]),
                "code": row["code"],
                "name": row["name"],
                "term": row["term"],
                "visibility": row["visibility"],
                "documents": int(row["documents"]),
                "published_documents": int(row["published_documents"]),
                "chunks": int(row["chunks"]),
                "students": int(row["students"]),
                "teachers": int(row["teachers"]),
            }
            for row in self.connection.execute(
                """
                SELECT c.id, c.code, c.name, c.term, c.visibility,
                       (SELECT COUNT(*) FROM documents d WHERE d.course_id = c.id) AS documents,
                       (SELECT COUNT(*) FROM documents d
                         WHERE d.course_id = c.id AND d.status = 'published') AS published_documents,
                       (SELECT COUNT(*) FROM chunks ch
                          JOIN documents d ON d.id = ch.document_id
                         WHERE d.course_id = c.id AND d.status = 'published') AS chunks,
                       (SELECT COUNT(*) FROM course_members m
                         WHERE m.course_id = c.id AND m.relation = 'student') AS students,
                       (SELECT COUNT(*) FROM course_members m
                         WHERE m.course_id = c.id AND m.relation = 'teacher') AS teachers
                FROM courses c
                ORDER BY c.id
                """
            )
        ]
        custom_courses = [
            {
                "id": int(row["id"]),
                "name": row["name"],
                "owner_id": row["account_id"],
                "owner_name": row["display_name"] or row["account_id"],
                "chunks": int(row["chunks"]),
                "updated_at": row["updated_at"],
            }
            for row in self.connection.execute(
                """
                SELECT uc.id, uc.name, uc.account_id, uc.updated_at,
                       p.display_name AS display_name,
                       (SELECT COUNT(*) FROM user_course_chunks ucc
                         WHERE ucc.user_course_id = uc.id) AS chunks
                FROM user_courses uc
                LEFT JOIN account_profiles p ON p.account_id = uc.account_id
                ORDER BY uc.updated_at DESC, uc.id DESC
                LIMIT 30
                """
            )
        ]
        return {
            "documents_by_status": statuses,
            "chunks_total": scalar("SELECT COUNT(*) FROM chunks"),
            "published_chunks": scalar(
                "SELECT COUNT(*) FROM chunks ch JOIN documents d ON d.id = ch.document_id "
                "WHERE d.status = 'published'"
            ),
            "note_chunks": scalar("SELECT COUNT(*) FROM note_chunks"),
            "custom_chunks": scalar("SELECT COUNT(*) FROM user_course_chunks"),
            "embedded_document_chunks": scalar(
                "SELECT COUNT(*) FROM embedding_index WHERE source_type = 'document'"
            ),
            "embedded_note_chunks": scalar(
                "SELECT COUNT(*) FROM embedding_index WHERE source_type = 'note'"
            ),
            "embedded_custom_chunks": scalar(
                "SELECT COUNT(*) FROM embedding_index WHERE source_type = 'custom'"
            ),
            "custom_course_total": scalar("SELECT COUNT(*) FROM user_courses"),
            "courses": courses,
            "custom_courses": custom_courses,
        }

    def admin_models_snapshot(self) -> dict[str, Any]:
        by_kind: dict[str, dict[str, int]] = {}
        for row in self.connection.execute(
            "SELECT kind, COUNT(*) AS providers, COUNT(DISTINCT owner_id) AS accounts "
            "FROM model_providers GROUP BY kind"
        ):
            by_kind[row["kind"]] = {
                "providers": int(row["providers"]),
                "accounts": int(row["accounts"]),
            }
        providers = [
            {
                "id": int(row["id"]),
                "owner_id": row["owner_id"],
                "owner_name": row["owner_name"] or row["owner_id"],
                "name": row["name"],
                "kind": row["kind"],
                "provider_type": row["provider_type"],
                "base_url": row["base_url"],
                "model": row["model"],
                "is_default": bool(row["is_default"]),
                "updated_at": row["updated_at"],
            }
            for row in self.connection.execute(
                """
                SELECT p.id, p.owner_id, p.name, p.kind, p.provider_type, p.base_url,
                       p.model, p.is_default, p.updated_at,
                       pr.display_name AS owner_name
                FROM model_providers p
                LEFT JOIN account_profiles pr ON pr.account_id = p.owner_id
                ORDER BY p.owner_id, p.kind, p.is_default DESC, p.id
                """
            )
        ]
        return {"by_kind": by_kind, "providers": providers}

    def admin_system_snapshot(self) -> dict[str, Any]:
        conn = self.connection
        page_count = int(conn.execute("PRAGMA page_count").fetchone()[0])
        page_size = int(conn.execute("PRAGMA page_size").fetchone()[0])
        schema = {
            row["component"]: int(row["version"])
            for row in conn.execute(
                "SELECT component, MAX(version) AS version FROM schema_migrations GROUP BY component"
            )
        }
        try:
            journal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0])
        except Exception:
            journal_mode = ""
        return {
            "db_size_bytes": page_count * page_size,
            "schema_versions": schema,
            "journal_mode": journal_mode,
        }

    # ------------------------------------------------------------------
    # Platform default retrieval providers (embedding / rerank)
    # ------------------------------------------------------------------
    def list_platform_providers(self) -> list[Any]:
        return self.connection.execute(
            "SELECT * FROM platform_providers ORDER BY kind"
        ).fetchall()

    def get_platform_provider(self, kind: str) -> Any:
        return self.connection.execute(
            "SELECT * FROM platform_providers WHERE kind = ?", (kind,)
        ).fetchone()

    def upsert_platform_provider(
        self,
        kind: str,
        *,
        name: str,
        provider_type: str,
        base_url: str,
        api_key_enc: str,
        model: str,
        extra_json: str,
        enabled: bool,
        now: datetime,
    ) -> Any:
        self.connection.execute(
            """
            INSERT INTO platform_providers (
                kind, name, provider_type, base_url, api_key_enc, model,
                extra_json, enabled, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(kind) DO UPDATE SET
                name = excluded.name,
                provider_type = excluded.provider_type,
                base_url = excluded.base_url,
                api_key_enc = excluded.api_key_enc,
                model = excluded.model,
                extra_json = excluded.extra_json,
                enabled = excluded.enabled,
                updated_at = excluded.updated_at
            """,
            (
                kind,
                name,
                provider_type,
                base_url,
                api_key_enc,
                model,
                extra_json,
                1 if enabled else 0,
                fmt_ts(now),
            ),
        )
        return self.get_platform_provider(kind)

    def delete_platform_provider(self, kind: str) -> bool:
        cursor = self.connection.execute(
            "DELETE FROM platform_providers WHERE kind = ?", (kind,)
        )
        return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # Teaching (teacher self-service courses) and course joining
    # ------------------------------------------------------------------
    def find_course_by_invite(self, invite_code: str) -> Any:
        return self.connection.execute(
            "SELECT * FROM courses WHERE invite_code = ? LIMIT 1", (invite_code,)
        ).fetchone()

    def set_course_invite_code(self, course_id: int, invite_code: str) -> None:
        self.connection.execute(
            "UPDATE courses SET invite_code = ? WHERE id = ?", (invite_code, course_id)
        )

    def teaching_courses(self, account_id: str | None) -> list[Any]:
        base = """
            SELECT c.id, c.code, c.name, c.term, c.visibility, c.invite_code,
                   (SELECT COUNT(*) FROM documents d WHERE d.course_id = c.id) AS documents,
                   (SELECT COUNT(*) FROM documents d
                     WHERE d.course_id = c.id AND d.status = 'published') AS published_documents,
                   (SELECT COUNT(*) FROM course_members m
                     WHERE m.course_id = c.id AND m.relation = 'student') AS students
            FROM courses c
        """
        if account_id is None:
            return self.connection.execute(base + " ORDER BY c.id DESC").fetchall()
        return self.connection.execute(
            base
            + """
            JOIN course_members t
              ON t.course_id = c.id AND t.relation = 'teacher' AND t.account_id = ?
            ORDER BY c.id DESC
            """,
            (account_id,),
        ).fetchall()

    # ------------------------------------------------------------------
    # Question gaps (student -> teacher knowledge gap loop)
    # ------------------------------------------------------------------
    def find_open_gap(self, course_id: int, student_id: str, question: str) -> Any:
        return self.connection.execute(
            "SELECT id FROM question_gaps WHERE course_id = ? AND student_id = ? "
            "AND question = ? AND status = 'open' LIMIT 1",
            (course_id, student_id, question),
        ).fetchone()

    def insert_question_gap(
        self, course_id: int, student_id: str, question: str, note: str, now: datetime
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO question_gaps (course_id, student_id, question, note, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (course_id, student_id, question, note, fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def list_teacher_gaps(self, account_id: str | None) -> list[Any]:
        base = """
            SELECT g.id, g.course_id, g.student_id, g.question, g.note, g.status,
                   g.created_at, g.resolved_at, g.resolved_by,
                   c.name AS course_name, c.code AS course_code,
                   p.display_name AS student_name
            FROM question_gaps g
            JOIN courses c ON c.id = g.course_id
            LEFT JOIN account_profiles p ON p.account_id = g.student_id
        """
        if account_id is None:
            return self.connection.execute(
                base + " ORDER BY CASE g.status WHEN 'open' THEN 0 ELSE 1 END, g.id DESC LIMIT 100"
            ).fetchall()
        return self.connection.execute(
            base
            + """
            JOIN course_members t
              ON t.course_id = g.course_id AND t.relation = 'teacher' AND t.account_id = ?
            ORDER BY CASE g.status WHEN 'open' THEN 0 ELSE 1 END, g.id DESC
            LIMIT 100
            """,
            (account_id,),
        ).fetchall()

    def get_question_gap(self, gap_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM question_gaps WHERE id = ?", (gap_id,)
        ).fetchone()

    def resolve_question_gap(self, gap_id: int, actor_id: str, now: datetime) -> None:
        self.connection.execute(
            "UPDATE question_gaps SET status = 'resolved', resolved_at = ?, resolved_by = ? "
            "WHERE id = ?",
            (fmt_ts(now), actor_id, gap_id),
        )

    # ------------------------------------------------------------------
    # Quizzes and attempts
    # ------------------------------------------------------------------
    def insert_quiz(
        self,
        account_id: str,
        workspace_id: int | None,
        title: str,
        topic: str,
        questions_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO quizzes (account_id, workspace_id, title, topic, questions_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (account_id, workspace_id, title, topic, questions_json, fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def get_quiz(self, quiz_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone()

    def list_quizzes(self, account_id: str, workspace_id: int | None = None) -> list[Any]:
        sql = """
            SELECT q.*,
                   (SELECT COUNT(*) FROM quiz_attempts a WHERE a.quiz_id = q.id) AS attempts,
                   (SELECT MAX(a.score) FROM quiz_attempts a WHERE a.quiz_id = q.id) AS best_score,
                   (SELECT a.score FROM quiz_attempts a WHERE a.quiz_id = q.id
                     ORDER BY a.id DESC LIMIT 1) AS last_score,
                   (SELECT a.total FROM quiz_attempts a WHERE a.quiz_id = q.id
                     ORDER BY a.id DESC LIMIT 1) AS last_total
            FROM quizzes q WHERE q.account_id = ?
        """
        params: list[Any] = [account_id]
        if workspace_id is not None:
            sql += " AND q.workspace_id = ?"
            params.append(int(workspace_id))
        sql += " ORDER BY q.id DESC LIMIT 20"
        return self.connection.execute(sql, params).fetchall()

    def insert_quiz_attempt(
        self,
        quiz_id: int,
        account_id: str,
        score: int,
        total: int,
        answers_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO quiz_attempts (quiz_id, account_id, score, total, answers_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (quiz_id, account_id, int(score), int(total), answers_json, fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def list_attempts_with_quiz(
        self, account_id: str, workspace_id: int | None = None
    ) -> list[Any]:
        sql = """
            SELECT a.id AS attempt_id, a.quiz_id, a.score, a.total, a.answers_json,
                   a.created_at, q.title AS quiz_title, q.topic AS quiz_topic,
                   q.questions_json, q.workspace_id
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            WHERE a.account_id = ?
        """
        params: list[Any] = [account_id]
        if workspace_id is not None:
            sql += " AND q.workspace_id = ?"
            params.append(int(workspace_id))
        sql += " ORDER BY a.id DESC LIMIT 50"
        return self.connection.execute(sql, params).fetchall()

    # ------------------------------------------------------------------
    # Assignments (AI-generated homework), submissions and Agent usage logs
    # ------------------------------------------------------------------
    def insert_assignment(
        self,
        course_id: int,
        teacher_id: str,
        workspace_id: int | None,
        title: str,
        instructions: str,
        questions_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO assignments (
                course_id, teacher_id, workspace_id, title, instructions, questions_json,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?, ?)
            """,
            (course_id, teacher_id, workspace_id, title, instructions, questions_json, fmt_ts(now), fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def get_assignment(self, assignment_id: int) -> Any:
        return self.connection.execute(
            """
            SELECT a.*, c.name AS course_name, c.code AS course_code,
                   p.display_name AS teacher_name
            FROM assignments a
            JOIN courses c ON c.id = a.course_id
            LEFT JOIN account_profiles p ON p.account_id = a.teacher_id
            WHERE a.id = ?
            """,
            (assignment_id,),
        ).fetchone()

    def update_assignment_fields(self, assignment_id: int, fields: dict[str, Any], now: datetime) -> None:
        allowed = {"status", "report_md", "report_json", "published_at", "title", "instructions"}
        sets: list[str] = []
        values: list[Any] = []
        for key, value in fields.items():
            if key in allowed:
                sets.append(f"{key} = ?")
                values.append(value)
        if not sets:
            return
        sets.append("updated_at = ?")
        values.append(fmt_ts(now))
        values.append(assignment_id)
        self.connection.execute(f"UPDATE assignments SET {', '.join(sets)} WHERE id = ?", values)

    def list_course_assignments(self, course_id: int, status: str | None = None) -> list[Any]:
        sql = """
            SELECT a.*, c.name AS course_name, p.display_name AS teacher_name,
                   (SELECT COUNT(*) FROM assignment_attempts t WHERE t.assignment_id = a.id) AS submissions,
                   (SELECT COUNT(*) FROM assignment_attempts t
                     WHERE t.assignment_id = a.id AND t.status = 'graded') AS graded
            FROM assignments a
            JOIN courses c ON c.id = a.course_id
            LEFT JOIN account_profiles p ON p.account_id = a.teacher_id
            WHERE a.course_id = ?
        """
        params: list[Any] = [course_id]
        if status:
            sql += " AND a.status = ?"
            params.append(status)
        sql += " ORDER BY a.id DESC"
        return self.connection.execute(sql, params).fetchall()

    def list_assignments_for_teacher(self, account_id: str) -> list[Any]:
        return self.connection.execute(
            """
            SELECT a.*, c.name AS course_name, c.code AS course_code,
                   (SELECT COUNT(*) FROM assignment_attempts t WHERE t.assignment_id = a.id) AS submissions,
                   (SELECT COUNT(*) FROM assignment_attempts t
                     WHERE t.assignment_id = a.id AND t.status = 'graded') AS graded
            FROM assignments a
            JOIN courses c ON c.id = a.course_id
            JOIN course_members m
              ON m.course_id = a.course_id AND m.relation = 'teacher' AND m.account_id = ?
            ORDER BY a.id DESC LIMIT 50
            """,
            (account_id,),
        ).fetchall()

    def list_published_assignments_for_student(self, account_id: str) -> list[Any]:
        return self.connection.execute(
            """
            SELECT a.id, a.course_id, a.title, a.instructions, a.questions_json, a.status,
                   a.created_at, a.published_at, c.name AS course_name, c.code AS course_code,
                   p.display_name AS teacher_name,
                   t.id AS attempt_id, t.score AS attempt_score, t.total AS attempt_total,
                   t.status AS attempt_status, t.created_at AS submitted_at
            FROM assignments a
            JOIN courses c ON c.id = a.course_id
            JOIN course_members m
              ON m.course_id = a.course_id AND m.relation = 'student' AND m.account_id = ?
            LEFT JOIN account_profiles p ON p.account_id = a.teacher_id
            LEFT JOIN assignment_attempts t
              ON t.assignment_id = a.id AND t.student_id = ?
            WHERE a.status IN ('published', 'closed')
            ORDER BY a.published_at DESC, a.id DESC
            """,
            (account_id, account_id),
        ).fetchall()

    def get_assignment_attempt(self, assignment_id: int, student_id: str) -> Any:
        return self.connection.execute(
            "SELECT * FROM assignment_attempts WHERE assignment_id = ? AND student_id = ?",
            (assignment_id, student_id),
        ).fetchone()

    def get_assignment_attempt_by_id(self, attempt_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM assignment_attempts WHERE id = ?", (attempt_id,)
        ).fetchone()

    def insert_assignment_attempt(
        self,
        assignment_id: int,
        student_id: str,
        *,
        answers_json: str,
        objective_score: float,
        objective_total: float,
        total: float,
        agent_used: bool,
        agent_logs_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO assignment_attempts (
                assignment_id, student_id, answers_json, score, total,
                objective_score, objective_total, status, agent_used, agent_logs_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'submitted', ?, ?, ?)
            """,
            (
                assignment_id,
                student_id,
                answers_json,
                float(objective_score),
                float(total),
                float(objective_score),
                float(objective_total),
                1 if agent_used else 0,
                agent_logs_json,
                fmt_ts(now),
            ),
        )
        return int(cursor.lastrowid)

    def update_assignment_attempt_grading(
        self,
        attempt_id: int,
        *,
        score: float,
        grading_json: str,
        now: datetime,
    ) -> None:
        self.connection.execute(
            """
            UPDATE assignment_attempts
            SET score = ?, status = 'graded', grading_json = ?, graded_at = ?
            WHERE id = ?
            """,
            (float(score), grading_json, fmt_ts(now), attempt_id),
        )

    def list_assignment_attempts(self, assignment_id: int) -> list[Any]:
        return self.connection.execute(
            """
            SELECT t.*, p.display_name AS student_name
            FROM assignment_attempts t
            LEFT JOIN account_profiles p ON p.account_id = t.student_id
            WHERE t.assignment_id = ?
            ORDER BY t.id
            """,
            (assignment_id,),
        ).fetchall()

    def list_course_student_ids(self, course_id: int) -> list[str]:
        rows = self.connection.execute(
            "SELECT account_id FROM course_members WHERE course_id = ? AND relation = 'student' ORDER BY account_id",
            (course_id,),
        ).fetchall()
        return [str(row["account_id"]) for row in rows]

    def list_course_teacher_ids(self, course_id: int) -> list[str]:
        rows = self.connection.execute(
            "SELECT account_id FROM course_members WHERE course_id = ? AND relation = 'teacher' ORDER BY account_id",
            (course_id,),
        ).fetchall()
        return [str(row["account_id"]) for row in rows]

    def insert_assignment_agent_log(
        self,
        assignment_id: int,
        student_id: str,
        *,
        question_index: int | None,
        question: str,
        answer: str,
        mode: str,
        citations_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO assignment_agent_logs (
                assignment_id, student_id, question_index, question, answer, mode, citations_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assignment_id,
                student_id,
                question_index,
                question,
                answer,
                mode,
                citations_json,
                fmt_ts(now),
            ),
        )
        return int(cursor.lastrowid)

    def list_assignment_agent_logs(
        self, assignment_id: int, student_id: str | None = None
    ) -> list[Any]:
        sql = """
            SELECT l.*, p.display_name AS student_name
            FROM assignment_agent_logs l
            LEFT JOIN account_profiles p ON p.account_id = l.student_id
            WHERE l.assignment_id = ?
        """
        params: list[Any] = [assignment_id]
        if student_id is not None:
            sql += " AND l.student_id = ?"
            params.append(student_id)
        sql += " ORDER BY l.id"
        return self.connection.execute(sql, params).fetchall()

    # ------------------------------------------------------------------
    # In-app notifications
    # ------------------------------------------------------------------
    def insert_notification(
        self,
        account_id: str,
        *,
        kind: str,
        title: str,
        body: str,
        link_json: str,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO notifications (account_id, kind, title, body, link_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (account_id, kind, title, body, link_json, fmt_ts(now)),
        )
        return int(cursor.lastrowid)

    def list_notifications(self, account_id: str, limit: int = 50) -> list[Any]:
        return self.connection.execute(
            """
            SELECT * FROM notifications WHERE account_id = ?
            ORDER BY read_at IS NOT NULL, id DESC LIMIT ?
            """,
            (account_id, int(limit)),
        ).fetchall()

    def count_unread_notifications(self, account_id: str) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) AS total FROM notifications WHERE account_id = ? AND read_at IS NULL",
            (account_id,),
        ).fetchone()
        return int(row["total"] if row is not None else 0)

    def mark_notification_read(self, notification_id: int, account_id: str, now: datetime) -> bool:
        cursor = self.connection.execute(
            "UPDATE notifications SET read_at = ? WHERE id = ? AND account_id = ? AND read_at IS NULL",
            (fmt_ts(now), notification_id, account_id),
        )
        if cursor.rowcount == 0:
            row = self.connection.execute(
                "SELECT id FROM notifications WHERE id = ? AND account_id = ?",
                (notification_id, account_id),
            ).fetchone()
            return row is not None
        return True

    def mark_all_notifications_read(self, account_id: str, now: datetime) -> int:
        cursor = self.connection.execute(
            "UPDATE notifications SET read_at = ? WHERE account_id = ? AND read_at IS NULL",
            (fmt_ts(now), account_id),
        )
        return int(cursor.rowcount)

    # ------------------------------------------------------------------
    # Lecture decks (teacher Agent -> PPT outline + .pptx)
    # ------------------------------------------------------------------
    def insert_lecture_deck(
        self,
        account_id: str,
        *,
        course_id: int | None,
        workspace_id: int | None,
        title: str,
        slides_json: str,
        file_name: str,
        file_size: int,
        pptx_blob: bytes,
        now: datetime,
    ) -> int:
        cursor = self.connection.execute(
            """
            INSERT INTO lecture_decks (
                account_id, course_id, workspace_id, title, slides_json,
                file_name, file_size, pptx_blob, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                course_id,
                workspace_id,
                title,
                slides_json,
                file_name,
                int(file_size),
                pptx_blob,
                fmt_ts(now),
            ),
        )
        return int(cursor.lastrowid)

    def get_lecture_deck(self, deck_id: int) -> Any:
        return self.connection.execute(
            "SELECT * FROM lecture_decks WHERE id = ?", (deck_id,)
        ).fetchone()
