"""AI 作业闭环：教师 Agent 出题/发布 → 学生作答（边做边问 Agent）→ 教师 Agent 批改与讲解报告。"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

from ....core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from ..content import fmt_ts
from ..models import Role
from ..rag.assignment import (
    DEFAULT_SHORT_COUNT,
    DEFAULT_SINGLE_COUNT,
    assignment_total_points,
    build_assignment_messages,
    build_grading_report,
    build_short_grade_messages,
    grade_objective,
    grade_short_fallback,
    normalize_answers,
    parse_assignment_payload,
    parse_short_grade_payload,
    public_assignment_questions,
)
from ..rag.prompt import build_rag_messages
from .access import require_profile


def _loads(raw: Any, default: Any) -> Any:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


class AssignmentEngine:
    repository: Any
    audit: Any
    gateway: Any
    clock: Any

    # ------------------------------------------------------------------
    # 权限与格式化辅助
    # ------------------------------------------------------------------
    def _is_course_teacher(self, account_id: str, row: Any) -> bool:
        return bool(
            self.repository.is_member(int(row["course_id"]), account_id, "teacher")
            or row["teacher_id"] == account_id
        )

    def _require_student_access(self, account_id: str, profile: Any, course_id: int) -> None:
        if profile.role != Role.STUDENT or not self.repository.is_member(course_id, account_id, "student"):
            raise Forbidden("只有加入该课程的学生可以查看和作答这份作业", rule="BR-11")

    @staticmethod
    def _brief(row: Any, *, submissions: int = 0, graded: int = 0) -> dict[str, Any]:
        questions = _loads(row["questions_json"], [])
        report = _loads(row["report_json"], {})
        return {
            "id": int(row["id"]),
            "course_id": int(row["course_id"]),
            "course_name": row["course_name"],
            "title": row["title"],
            "instructions": row["instructions"],
            "status": row["status"],
            "question_count": len(questions),
            "total_points": assignment_total_points(questions),
            "submissions": submissions,
            "graded": graded,
            "has_report": bool(row["report_md"]),
            "average_score": report.get("average_score") if isinstance(report, dict) else None,
            "created_at": row["created_at"],
            "published_at": row["published_at"],
        }

    @staticmethod
    def _tool_setup(base: dict[str, Any], missing: list[str]) -> dict[str, Any]:
        names = {"chat": "对话模型（Chat）", "embedding": "向量模型（Embedding）"}
        answer = (
            "请先在「模型服务设置」中配置"
            + "、".join(names[item] for item in missing)
            + "服务，保存并设为默认后再使用课程 Agent 的教学工具。"
        )
        return {
            **base,
            "route": "setup_required",
            "mode": "setup_required",
            "direct_answer": answer,
            "citations": [],
            "meta": {"missing": missing},
        }

    # ------------------------------------------------------------------
    # 教师：在课程 Agent 中生成作业草稿
    # ------------------------------------------------------------------
    def teacher_generate_assignment(
        self,
        account_id: str,
        profile: Any,
        conversation: Any,
        workspace: Any,
        course: Any,
        request_text: str,
        timestamp: datetime,
        *,
        base: dict[str, Any],
        ip: str = "",
    ) -> dict[str, Any]:
        missing = []
        chat_provider = self.provider_runtime(account_id, "chat")
        embedding_provider = self.provider_runtime(account_id, "embedding")
        if chat_provider is None:
            missing.append("chat")
        if embedding_provider is None:
            missing.append("embedding")
        if missing:
            return self._tool_setup(base, missing)

        retrieval = self.retrieve(account_id, int(workspace["id"]), request_text, now=timestamp)
        hits = retrieval["hits"][:8]
        if not hits:
            return {
                **base,
                "route": "assignment",
                "mode": "refused",
                "direct_answer": (
                    "当前课程还没有可检索的已发布资料，暂时无法出题。\n\n"
                    "请先在「教师工作台」上传并发布本课程的课件或讲稿，再对我说“根据我的课件出一份练习作业”。"
                ),
                "citations": [],
                "meta": {"tool": "assignment_generate", "error": "no_materials", "course_id": int(course.id)},
            }

        messages = build_assignment_messages(
            hits,
            workspace_name=workspace["name"],
            course_name=course.name,
            single_count=DEFAULT_SINGLE_COUNT,
            short_count=DEFAULT_SHORT_COUNT,
        )
        try:
            raw = self.gateway.chat(messages, chat_provider, temperature=0.4)
        except Exception as exc:
            raise ValidationFailed(f"出题模型调用失败：{exc}") from exc
        try:
            payload = parse_assignment_payload(
                raw,
                hits,
                course_name=course.name,
                single_count=DEFAULT_SINGLE_COUNT,
                short_count=DEFAULT_SHORT_COUNT,
            )
        except ValueError as exc:
            raise ValidationFailed(f"出题失败：{exc}") from exc

        questions = payload["questions"]
        single_count = sum(1 for item in questions if item["type"] == "single")
        short_count = sum(1 for item in questions if item["type"] == "short")
        total_points = assignment_total_points(questions)
        assignment_id = self.repository.insert_assignment(
            int(course.id),
            account_id,
            int(workspace["id"]),
            payload["title"],
            payload["instructions"],
            json.dumps(questions, ensure_ascii=False),
            timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="assignment.generate",
            target_type="assignment",
            target_id=str(assignment_id),
            details={
                "course_id": int(course.id),
                "single": single_count,
                "short": short_count,
                "total_points": total_points,
            },
            ip=ip,
            now=timestamp,
        )

        lines = [
            f"已根据本课程已发布的课件 / 讲稿生成作业草稿 **《{payload['title']}》**。",
            "",
            f"共 **{len(questions)}** 题（单选 {single_count} 道 · 简答 {short_count} 道），满分 **{total_points:g}** 分。",
            f"作答说明：{payload['instructions']}",
            "",
        ]
        for index, item in enumerate(questions, start=1):
            if item["type"] == "single":
                lines.append(f"**{index}.（单选，{item['points']:g} 分）** {item['stem']}")
                for opt_index, option in enumerate(item["options"]):
                    lines.append(f"{chr(65 + opt_index)}. {option}")
                answer_label = chr(65 + int(item["answer_index"]))
                explanation = f"　解析：{item['explanation']}" if item.get("explanation") else ""
                lines.append(f"> 答案：{answer_label}{explanation}")
                citation = item.get("citation") or {}
                if citation.get("document_title"):
                    lines.append(f"> 出处：《{citation['document_title']}》")
            else:
                lines.append(f"**{index}.（简答，{item['points']:g} 分）** {item['stem']}")
                lines.append(f"> 参考答案：{item['reference_answer']}")
                if item.get("explanation"):
                    lines.append(f"> 评分要点：{item['explanation']}")
            lines.append("")
        lines.append("核对无误后点击下方卡片「发布给全班学生」；学生会在「课程作业」收到通知，作答时也可以边做边向课程 Agent 提问。")

        return {
            **base,
            "route": "assignment",
            "mode": "assignment",
            "direct_answer": "\n".join(lines),
            "citations": self._citations_from_hits(hits[:4]),
            "meta": {
                "tool": "assignment_generate",
                "assignment_id": assignment_id,
                "assignment_title": payload["title"],
                "question_count": len(questions),
                "single_count": single_count,
                "short_count": short_count,
                "total_points": total_points,
                "status": "draft",
                "course_id": int(course.id),
                "course_name": course.name,
            },
        }

    # ------------------------------------------------------------------
    # 教师：发布作业并通知班级学生
    # ------------------------------------------------------------------
    def publish_assignment(
        self, account_id: str, assignment_id: int, *, now: datetime | None = None, ip: str = ""
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_assignment(int(assignment_id))
        if row is None:
            raise NotFound("作业不存在")
        if profile.role != Role.TEACHER or not self._is_course_teacher(account_id, row):
            raise Forbidden("只有该课程的任课教师可以发布作业", rule="PR-05")
        if row["status"] == "published":
            return {
                "id": int(row["id"]),
                "status": "published",
                "already_published": True,
                "notified": 0,
                "published_at": row["published_at"],
            }
        if row["status"] != "draft":
            raise ValidationFailed("只有草稿状态的作业可以发布")
        timestamp = now or self.clock.now()
        self.repository.update_assignment_fields(
            int(assignment_id), {"status": "published", "published_at": fmt_ts(timestamp)}, timestamp
        )
        questions = _loads(row["questions_json"], [])
        students = self.repository.list_course_student_ids(int(row["course_id"]))
        teacher_name = row["teacher_name"] or account_id
        link_json = json.dumps(
            {"kind": "assignment", "assignment_id": int(assignment_id), "course_id": int(row["course_id"])},
            ensure_ascii=False,
        )
        for student_id in students:
            self.repository.insert_notification(
                student_id,
                kind="assignment",
                title=f"新作业：{row['title']}",
                body=(
                    f"{row['course_name']} · {teacher_name} 发布了作业（{len(questions)} 题，"
                    f"{assignment_total_points(questions):g} 分），请在「课程作业」中完成。"
                ),
                link_json=link_json,
                now=timestamp,
            )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="assignment.publish",
            target_type="assignment",
            target_id=str(assignment_id),
            details={"course_id": int(row["course_id"]), "notified": len(students)},
            ip=ip,
            now=timestamp,
        )
        return {
            "id": int(assignment_id),
            "status": "published",
            "already_published": False,
            "notified": len(students),
            "published_at": fmt_ts(timestamp),
            "title": row["title"],
        }

    # ------------------------------------------------------------------
    # 列表与详情
    # ------------------------------------------------------------------
    def list_assignments(self, account_id: str) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        if profile.role == Role.TEACHER:
            rows = self.repository.list_assignments_for_teacher(account_id)
            return {
                "role": "teacher",
                "assignments": [
                    self._brief(row, submissions=int(row["submissions"] or 0), graded=int(row["graded"] or 0))
                    for row in rows
                ],
            }
        rows = self.repository.list_published_assignments_for_student(account_id)
        result = []
        for row in rows:
            questions = _loads(row["questions_json"], [])
            attempt = None
            if row["attempt_id"] is not None:
                attempt = {
                    "id": int(row["attempt_id"]),
                    "status": row["attempt_status"],
                    "score": float(row["attempt_score"]) if row["attempt_status"] == "graded" else None,
                    "total": float(row["attempt_total"]),
                    "submitted_at": row["submitted_at"],
                }
            result.append(
                {
                    "id": int(row["id"]),
                    "course_id": int(row["course_id"]),
                    "course_name": row["course_name"],
                    "course_code": row["course_code"],
                    "teacher_name": row["teacher_name"] or "",
                    "title": row["title"],
                    "instructions": row["instructions"],
                    "status": row["status"],
                    "question_count": len(questions),
                    "total_points": assignment_total_points(questions),
                    "published_at": row["published_at"],
                    "created_at": row["created_at"],
                    "attempt": attempt,
                }
            )
        return {"role": "student", "assignments": result}

    def get_assignment_detail(self, account_id: str, assignment_id: int) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_assignment(int(assignment_id))
        if row is None:
            raise NotFound("作业不存在")
        questions = _loads(row["questions_json"], [])
        course_id = int(row["course_id"])
        is_teacher = profile.role == Role.TEACHER and self._is_course_teacher(account_id, row)
        if is_teacher:
            attempts_rows = self.repository.list_assignment_attempts(int(assignment_id))
            attempts = []
            for attempt in attempts_rows:
                attempts.append(
                    {
                        "id": int(attempt["id"]),
                        "student_id": attempt["student_id"],
                        "student_name": attempt["student_name"] or attempt["student_id"],
                        "status": attempt["status"],
                        "score": float(attempt["score"]),
                        "total": float(attempt["total"]),
                        "objective_score": float(attempt["objective_score"]),
                        "objective_total": float(attempt["objective_total"]),
                        "agent_used": bool(attempt["agent_used"]),
                        "agent_queries": len(_loads(attempt["agent_logs_json"], [])),
                        "submitted_at": attempt["created_at"],
                        "graded_at": attempt["graded_at"],
                        "answers": _loads(attempt["answers_json"], []),
                        "grading": _loads(attempt["grading_json"], []),
                    }
                )
            return {
                "role": "teacher",
                "assignment": {
                    "id": int(row["id"]),
                    "course_id": course_id,
                    "course_name": row["course_name"],
                    "title": row["title"],
                    "instructions": row["instructions"],
                    "status": row["status"],
                    "questions": questions,
                    "total_points": assignment_total_points(questions),
                    "created_at": row["created_at"],
                    "published_at": row["published_at"],
                    "report_md": row["report_md"],
                    "report_json": _loads(row["report_json"], {}),
                    "submissions": len(attempts),
                    "attempts": attempts,
                },
            }
        if row["status"] not in {"published", "closed"}:
            raise NotFound("作业不存在或尚未发布")
        self._require_student_access(account_id, profile, course_id)
        attempt_row = self.repository.get_assignment_attempt(int(assignment_id), account_id)
        logs = self.repository.list_assignment_agent_logs(int(assignment_id), account_id)
        my_attempt = None
        if attempt_row is not None:
            graded = attempt_row["status"] == "graded"
            grading = _loads(attempt_row["grading_json"], [])
            my_attempt = {
                "id": int(attempt_row["id"]),
                "status": attempt_row["status"],
                "submitted_at": attempt_row["created_at"],
                "graded_at": attempt_row["graded_at"],
                "score": float(attempt_row["score"]) if graded else None,
                "total": float(attempt_row["total"]),
                "objective_score": float(attempt_row["objective_score"]),
                "objective_total": float(attempt_row["objective_total"]),
                "agent_used": bool(attempt_row["agent_used"]),
                "agent_queries": len(logs),
                "answers": _loads(attempt_row["answers_json"], []),
                "results": grading if graded else [],
            }
        return {
            "role": "student",
            "assignment": {
                "id": int(row["id"]),
                "course_id": course_id,
                "course_name": row["course_name"],
                "course_code": row["course_code"],
                "teacher_name": row["teacher_name"] or "",
                "title": row["title"],
                "instructions": row["instructions"],
                "status": row["status"],
                "questions": public_assignment_questions(questions),
                "total_points": assignment_total_points(questions),
                "published_at": row["published_at"],
            },
            "my_attempt": my_attempt,
            "agent_queries": [
                {
                    "id": int(log["id"]),
                    "question_index": log["question_index"],
                    "question": log["question"],
                    "answer": log["answer"],
                    "mode": log["mode"],
                    "created_at": log["created_at"],
                }
                for log in logs
            ],
        }

    # ------------------------------------------------------------------
    # 学生：边做边问课程 Agent（记录使用情况）
    # ------------------------------------------------------------------
    def ask_assignment_agent(
        self,
        account_id: str,
        assignment_id: int,
        *,
        question: str,
        question_index: int | None = None,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_assignment(int(assignment_id))
        if row is None or row["status"] not in {"published", "closed"}:
            raise NotFound("作业不存在或尚未发布")
        self._require_student_access(account_id, profile, int(row["course_id"]))
        existing = self.repository.get_assignment_attempt(int(assignment_id), account_id)
        if existing is not None:
            raise Conflict("你已提交这份作业，不能再记录新的 Agent 提问")
        cleaned = str(question or "").strip()
        if not cleaned:
            raise ValidationFailed("请输入要向 Agent 提问的问题")
        if len(cleaned) > 500:
            raise ValidationFailed("问题最多 500 字")
        questions = _loads(row["questions_json"], [])
        q_index: int | None = None
        if question_index is not None:
            try:
                candidate = int(question_index)
            except (TypeError, ValueError):
                candidate = -1
            if 0 <= candidate < len(questions):
                q_index = candidate
        chat_provider = self.provider_runtime(account_id, "chat")
        if chat_provider is None:
            raise ValidationFailed("请先在「模型服务设置」接入你的对话模型，再向课程 Agent 提问")
        embedding_provider = self.provider_runtime(account_id, "embedding")
        if embedding_provider is None:
            raise ValidationFailed("当前没有可用的向量模型，无法检索课程资料")
        timestamp = now or self.clock.now()
        retrieval = self.course_retrieve(account_id, int(row["course_id"]), cleaned, now=timestamp, top_k=4)
        hits = retrieval["hits"]
        if not hits:
            answer = (
                "课程资料里暂时没有找到与这个问题相关的依据。\n\n"
                "可以换一种问法，或先把这题标记下来，等老师批改后再看讲解。"
            )
            mode = "refused"
            citations: list[dict[str, Any]] = []
        else:
            messages = build_rag_messages(
                cleaned,
                hits,
                history=[],
                workspace_name=f"{row['course_name']} · 作业答疑",
                course_names=[row["course_name"]],
            )
            try:
                answer = str(self.gateway.chat(messages, chat_provider, temperature=0.25)).strip()
            except Exception as exc:
                raise ValidationFailed(f"答疑模型调用失败：{exc}") from exc
            if not answer:
                raise ValidationFailed("模型没有返回内容，请稍后再试")
            mode = "rag"
            citations = self._citations_from_hits(hits[:3])
        log_id = self.repository.insert_assignment_agent_log(
            int(assignment_id),
            account_id,
            question_index=q_index,
            question=cleaned,
            answer=answer[:4000],
            mode=mode,
            citations_json=json.dumps(
                [
                    {"document_title": item.get("document_title"), "snippet": item.get("snippet")}
                    for item in citations
                ],
                ensure_ascii=False,
            ),
            now=timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="assignment.ask",
            target_type="assignment",
            target_id=str(assignment_id),
            details={"question_index": q_index, "mode": mode},
            ip=ip,
            now=timestamp,
        )
        return {
            "log_id": log_id,
            "answer": answer,
            "mode": mode,
            "citations": citations,
            "question_index": q_index,
            "created_at": fmt_ts(timestamp),
        }

    # ------------------------------------------------------------------
    # 学生：提交作业（客观题自动判分，简答题等待教师 Agent 批改）
    # ------------------------------------------------------------------
    def submit_assignment(
        self,
        account_id: str,
        assignment_id: int,
        answers: list[Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_assignment(int(assignment_id))
        if row is None or row["status"] != "published":
            raise NotFound("作业不存在或尚未发布")
        self._require_student_access(account_id, profile, int(row["course_id"]))
        if self.repository.get_assignment_attempt(int(assignment_id), account_id) is not None:
            raise Conflict("你已经提交过这份作业，不能重复提交")
        questions = _loads(row["questions_json"], [])
        if not isinstance(answers, list):
            raise ValidationFailed("请提交答案列表")
        normalized = normalize_answers(questions, answers[: len(questions)])
        objective = grade_objective(questions, normalized)
        total = assignment_total_points(questions)
        logs = self.repository.list_assignment_agent_logs(int(assignment_id), account_id)
        agent_logs_json = json.dumps(
            [
                {
                    "question_index": log["question_index"],
                    "question": log["question"],
                    "mode": log["mode"],
                    "created_at": log["created_at"],
                }
                for log in logs
            ],
            ensure_ascii=False,
        )
        timestamp = now or self.clock.now()
        attempt_id = self.repository.insert_assignment_attempt(
            int(assignment_id),
            account_id,
            answers_json=json.dumps(normalized, ensure_ascii=False),
            objective_score=objective["score"],
            objective_total=objective["total"],
            total=total,
            agent_used=bool(logs),
            agent_logs_json=agent_logs_json,
            now=timestamp,
        )
        student_name = profile.display_name or account_id
        link_json = json.dumps(
            {"kind": "submission", "assignment_id": int(assignment_id), "course_id": int(row["course_id"])},
            ensure_ascii=False,
        )
        for teacher_id in self.repository.list_course_teacher_ids(int(row["course_id"])):
            self.repository.insert_notification(
                teacher_id,
                kind="submission",
                title=f"{student_name} 提交了《{row['title']}》",
                body="可以在课程 Agent 里说“帮我批改这些作业，并统计错题情况，生成讲解报告”。",
                link_json=link_json,
                now=timestamp,
            )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="assignment.submit",
            target_type="assignment",
            target_id=str(assignment_id),
            details={"attempt_id": attempt_id, "agent_queries": len(logs)},
            ip=ip,
            now=timestamp,
        )
        short_count = sum(1 for item in questions if item.get("type") == "short")
        return {
            "attempt_id": attempt_id,
            "assignment_id": int(assignment_id),
            "status": "submitted",
            "submitted_at": fmt_ts(timestamp),
            "total": total,
            "objective_total": objective["total"],
            "short_count": short_count,
            "agent_used": bool(logs),
            "agent_queries": len(logs),
            "message": "作业已提交，等待老师批改" if short_count else "作业已提交，等待老师发布批改结果",
        }

    # ------------------------------------------------------------------
    # 教师：批改（简答由 Agent 评分）、统计错题并生成讲解报告
    # ------------------------------------------------------------------
    def grade_assignment(
        self, account_id: str, assignment_id: int, *, now: datetime | None = None, ip: str = ""
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_assignment(int(assignment_id))
        if row is None:
            raise NotFound("作业不存在")
        if profile.role != Role.TEACHER or not self._is_course_teacher(account_id, row):
            raise Forbidden("只有该课程的任课教师可以批改作业", rule="PR-05")
        questions = _loads(row["questions_json"], [])
        attempts_rows = self.repository.list_assignment_attempts(int(assignment_id))
        if not attempts_rows:
            raise ValidationFailed("还没有学生提交这份作业，暂时无法批改")
        timestamp = now or self.clock.now()
        chat_provider = self.provider_runtime(account_id, "chat")
        logs_rows = self.repository.list_assignment_agent_logs(int(assignment_id))
        logs_by_student: dict[str, list[dict[str, Any]]] = {}
        for log in logs_rows:
            logs_by_student.setdefault(log["student_id"], []).append(
                {
                    "student_id": log["student_id"],
                    "student_name": log["student_name"] or log["student_id"],
                    "question_index": log["question_index"],
                    "question": log["question"],
                    "mode": log["mode"],
                }
            )
        report_attempts: list[dict[str, Any]] = []
        graded_count = 0
        short_total = sum(
            float(item.get("points") or 0) for item in questions if item.get("type") == "short"
        )
        for attempt in attempts_rows:
            answers = normalize_answers(questions, _loads(attempt["answers_json"], []))
            short_results: list[dict[str, Any]] = []
            if short_total > 0:
                if chat_provider is not None:
                    messages = build_short_grade_messages(
                        questions, answers, attempt["student_name"] or attempt["student_id"]
                    )
                    try:
                        raw = self.gateway.chat(messages, chat_provider, temperature=0.1)
                        short_results = parse_short_grade_payload(raw, questions, answers)
                    except Exception as exc:
                        logger.warning("AI short-answer grading failed, using keyword fallback: %s", exc)
                        short_results = grade_short_fallback(questions, answers)
                else:
                    short_results = grade_short_fallback(questions, answers)
            short_by_index = {item["index"]: item for item in short_results}
            objective = grade_objective(questions, answers)
            grading: list[dict[str, Any]] = []
            total_score = 0.0
            for index, item in enumerate(questions):
                points = float(item.get("points") or 0)
                if item.get("type") == "short":
                    result = short_by_index.get(index, {"score": 0.0, "comment": ""})
                    score = float(result.get("score", 0.0))
                    total_score += score
                    grading.append(
                        {
                            "index": index,
                            "type": "short",
                            "score": score,
                            "points": points,
                            "text": answers[index].get("text", "") if index < len(answers) else "",
                            "comment": result.get("comment", ""),
                            "fallback": bool(result.get("fallback", False)),
                            "reference_answer": item.get("reference_answer", ""),
                            "explanation": item.get("explanation", ""),
                            "citation": item.get("citation"),
                        }
                    )
                else:
                    selected = answers[index].get("selected") if index < len(answers) else None
                    correct = selected is not None and selected == item.get("answer_index")
                    score = points if correct else 0.0
                    total_score += score
                    grading.append(
                        {
                            "index": index,
                            "type": "single",
                            "correct": correct,
                            "score": score,
                            "points": points,
                            "selected": selected,
                            "answer_index": item.get("answer_index"),
                            "explanation": item.get("explanation", ""),
                            "citation": item.get("citation"),
                        }
                    )
            total_score = round(total_score, 2)
            self.repository.update_assignment_attempt_grading(
                int(attempt["id"]),
                score=total_score,
                grading_json=json.dumps(grading, ensure_ascii=False),
                now=timestamp,
            )
            graded_count += 1
            report_attempts.append(
                {
                    "student_id": attempt["student_id"],
                    "student_name": attempt["student_name"] or attempt["student_id"],
                    "objective_score": objective["score"],
                    "objective_total": objective["total"],
                    "short_results": short_results,
                    "short_total": short_total,
                    "answers": answers,
                    "agent_logs": logs_by_student.get(attempt["student_id"], []),
                    "graded_at": fmt_ts(timestamp),
                }
            )
        report_md, stats = build_grading_report(
            assignment_title=row["title"],
            course_name=row["course_name"],
            questions=questions,
            attempts=report_attempts,
        )
        self.repository.update_assignment_fields(
            int(assignment_id),
            {"report_md": report_md, "report_json": json.dumps(stats, ensure_ascii=False)},
            timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="assignment.grade",
            target_type="assignment",
            target_id=str(assignment_id),
            details={
                "graded": graded_count,
                "average_score": stats.get("average_score"),
                "submissions": len(attempts_rows),
            },
            ip=ip,
            now=timestamp,
        )
        return {
            "assignment_id": int(assignment_id),
            "title": row["title"],
            "graded": graded_count,
            "submissions": len(attempts_rows),
            "report_md": report_md,
            "stats": stats,
        }

    def teacher_grade_reply(
        self,
        account_id: str,
        profile: Any,
        conversation: Any,
        workspace: Any,
        course: Any,
        request_text: str,
        timestamp: datetime,
        *,
        base: dict[str, Any],
        ip: str = "",
    ) -> dict[str, Any]:
        rows = self.repository.list_course_assignments(int(course.id), status="published")
        if not rows:
            return {
                **base,
                "route": "assignment",
                "mode": "assignment",
                "direct_answer": (
                    "这门课还没有已发布的作业可以批改。\n\n"
                    "可以先对我说“根据我的课件和讲稿，出一份本节课的练习作业”，生成后点击卡片发布给学生。"
                ),
                "citations": [],
                "meta": {"tool": "assignment_grade", "error": "no_assignment", "course_id": int(course.id)},
            }
        row = rows[0]
        try:
            result = self.grade_assignment(account_id, int(row["id"]), now=timestamp, ip=ip)
        except ValidationFailed as exc:
            return {
                **base,
                "route": "assignment",
                "mode": "assignment",
                "direct_answer": f"《{row['title']}》暂时无法批改：{exc.message}",
                "citations": [],
                "meta": {
                    "tool": "assignment_grade",
                    "assignment_id": int(row["id"]),
                    "error": "no_submissions",
                },
            }
        direct = (
            f"已批改《{result['title']}》的 **{result['graded']}** 份提交，并生成错题统计与讲解报告：\n\n"
            + result["report_md"]
        )
        return {
            **base,
            "route": "assignment",
            "mode": "assignment",
            "direct_answer": direct,
            "citations": [],
            "meta": {
                "tool": "assignment_grade",
                "assignment_id": int(row["id"]),
                "assignment_title": result["title"],
                "graded_count": result["graded"],
                "average_score": result["stats"].get("average_score"),
            },
        }

    # ------------------------------------------------------------------
    # 站内通知
    # ------------------------------------------------------------------
    def list_notifications(self, account_id: str) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        rows = self.repository.list_notifications(account_id)
        return {
            "notifications": [
                {
                    "id": int(row["id"]),
                    "kind": row["kind"],
                    "title": row["title"],
                    "body": row["body"],
                    "link": _loads(row["link_json"], {}),
                    "read": row["read_at"] is not None,
                    "created_at": row["created_at"],
                }
                for row in rows
            ],
            "unread": self.repository.count_unread_notifications(account_id),
        }

    def mark_notification_read(self, account_id: str, notification_id: int) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        ok = self.repository.mark_notification_read(int(notification_id), account_id, self.clock.now())
        if not ok:
            raise NotFound("通知不存在")
        return {"id": int(notification_id), "unread": self.repository.count_unread_notifications(account_id)}

    def mark_all_notifications_read(self, account_id: str) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        updated = self.repository.mark_all_notifications_read(account_id, self.clock.now())
        return {"updated": updated, "unread": 0}
