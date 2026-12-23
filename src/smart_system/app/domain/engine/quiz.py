"""Course-grounded quiz engine: generate, grade and collect wrong answers."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ....core.errors import NotFound, ValidationFailed
from ..content import fmt_ts
from ..rag.quiz import (
    QUIZ_COUNT_MAX,
    QUIZ_COUNT_MIN,
    build_quiz_messages,
    grade_quiz,
    parse_quiz_payload,
    public_questions,
)
from .access import require_profile


class QuizEngine:
    repository: Any
    audit: Any
    gateway: Any
    clock: Any

    def generate_quiz(
        self,
        account_id: str,
        *,
        workspace_id: int,
        topic: str = "",
        count: int = 4,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        workspace = self._owned_workspace(account_id, int(workspace_id))
        clean_topic = str(topic or "").strip()
        if len(clean_topic) > 80:
            raise ValidationFailed("出题主题最多 80 字")
        try:
            wanted = int(count)
        except (TypeError, ValueError):
            wanted = 4
        wanted = max(QUIZ_COUNT_MIN, min(QUIZ_COUNT_MAX, wanted))
        timestamp = now or self.clock.now()

        chat_provider = self.provider_runtime(account_id, "chat")
        if chat_provider is None:
            raise ValidationFailed("请先在「模型服务设置」接入对话模型，再生成课程自测")
        embedding_provider = self.provider_runtime(account_id, "embedding")
        if embedding_provider is None:
            raise ValidationFailed("当前没有可用的向量模型，无法检索课程资料出题")

        query = clean_topic or "课程核心概念、重点原理与常见考点"
        retrieval = self.retrieve(account_id, int(workspace["id"]), query, now=timestamp)
        hits = retrieval["hits"][:6]
        if not hits:
            raise ValidationFailed("当前 Agent 所选课程暂无可检索资料，请先选择有资料的课程或上传资料后再试")

        messages = build_quiz_messages(
            hits, wanted, topic=clean_topic, workspace_name=workspace["name"]
        )
        try:
            raw = self.gateway.chat(messages, chat_provider, temperature=0.4)
        except Exception as exc:
            raise ValidationFailed(f"出题模型调用失败：{exc}") from exc
        try:
            questions = parse_quiz_payload(raw, hits, wanted)
        except ValueError as exc:
            raise ValidationFailed(f"出题失败：{exc}") from exc

        title = f"{clean_topic or workspace['name']} · 自测"
        if len(title) > 60:
            title = title[:60]
        quiz_id = self.repository.insert_quiz(
            account_id,
            int(workspace["id"]),
            title,
            clean_topic,
            json.dumps(questions, ensure_ascii=False),
            timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=require_profile(self.repository, account_id).role.value,
            action="quiz.generate",
            target_type="quiz",
            target_id=str(quiz_id),
            details={"count": len(questions), "workspace_id": int(workspace["id"])},
            ip=ip,
            now=timestamp,
        )
        return {
            "id": quiz_id,
            "workspace_id": int(workspace["id"]),
            "title": title,
            "topic": clean_topic,
            "created_at": fmt_ts(timestamp),
            "questions": public_questions(questions),
        }

    def list_quizzes(
        self, account_id: str, *, workspace_id: int | None = None
    ) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        rows = self.repository.list_quizzes(account_id, workspace_id)
        quizzes = []
        for row in rows:
            try:
                questions = json.loads(row["questions_json"])
            except ValueError:
                questions = []
            quizzes.append(
                {
                    "id": int(row["id"]),
                    "workspace_id": row["workspace_id"],
                    "title": row["title"],
                    "topic": row["topic"],
                    "created_at": row["created_at"],
                    "question_count": len(questions),
                    "questions": public_questions(questions),
                    "attempts": int(row["attempts"] or 0),
                    "best_score": row["best_score"],
                    "last_score": row["last_score"],
                    "last_total": row["last_total"],
                }
            )
        return {"quizzes": quizzes}

    def submit_quiz(
        self,
        account_id: str,
        quiz_id: int,
        answers: list[Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_quiz(int(quiz_id))
        if row is None or row["account_id"] != account_id:
            raise NotFound("测验不存在或不属于当前账号")
        try:
            questions = json.loads(row["questions_json"])
        except ValueError as exc:
            raise ValidationFailed("测验数据损坏，请重新生成") from exc
        if not isinstance(answers, list):
            raise ValidationFailed("请提交答案列表")
        cleaned: list[int | None] = []
        for item in answers[: len(questions)]:
            cleaned.append(item if isinstance(item, int) and not isinstance(item, bool) else None)
        while len(cleaned) < len(questions):
            cleaned.append(None)
        result = grade_quiz(questions, cleaned)
        timestamp = now or self.clock.now()
        answers_json = json.dumps(
            [
                {
                    "index": item["index"],
                    "selected": item["selected"],
                    "correct": item["correct"],
                }
                for item in result["results"]
            ],
            ensure_ascii=False,
        )
        attempt_id = self.repository.insert_quiz_attempt(
            int(quiz_id),
            account_id,
            result["score"],
            result["total"],
            answers_json,
            timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="quiz.submit",
            target_type="quiz",
            target_id=str(quiz_id),
            details={"score": result["score"], "total": result["total"]},
            ip=ip,
            now=timestamp,
        )
        return {
            "quiz_id": int(quiz_id),
            "attempt_id": attempt_id,
            "score": result["score"],
            "total": result["total"],
            "results": result["results"],
            "created_at": fmt_ts(timestamp),
        }

    def quiz_wrongs(
        self, account_id: str, *, workspace_id: int | None = None
    ) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        rows = self.repository.list_attempts_with_quiz(account_id, workspace_id)
        wrongs: list[dict[str, Any]] = []
        seen: set[str] = set()
        for row in rows:
            try:
                questions = json.loads(row["questions_json"])
                answers = json.loads(row["answers_json"])
            except ValueError:
                continue
            for answer in answers:
                if answer.get("correct"):
                    continue
                index = answer.get("index")
                if not isinstance(index, int) or not 0 <= index < len(questions):
                    continue
                item = questions[index]
                question_text = str(item.get("question") or "")
                if not question_text or question_text in seen:
                    continue
                seen.add(question_text)
                wrongs.append(
                    {
                        "quiz_id": int(row["quiz_id"]),
                        "quiz_title": row["quiz_title"],
                        "created_at": row["created_at"],
                        "question": question_text,
                        "options": item.get("options") or [],
                        "answer_index": item.get("answer_index"),
                        "explanation": item.get("explanation") or "",
                        "citation": item.get("citation"),
                        "selected": answer.get("selected"),
                    }
                )
                if len(wrongs) >= 30:
                    return {"wrongs": wrongs, "count": len(wrongs)}
        return {"wrongs": wrongs, "count": len(wrongs)}
