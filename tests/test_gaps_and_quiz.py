"""Knowledge gap feedback loop and course-grounded quiz tests."""

from __future__ import annotations

import json

import pytest

from tests.helpers import PASSWORD, login
from tests.test_agent_rag import FakeGateway


def _teacher_course_with_doc(client, ctx, code="GAP101"):
    for account_id, role in (("t1", "teacher"), ("t2", "teacher"), ("s1", "student"), ("s2", "student")):
        ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)
    teacher = login(client, "t1")
    created = client.post(
        "/api/teaching/courses",
        headers=teacher,
        json={"code": code, "name": "软件测试基础", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert created.status_code == 201, created.text
    course = created.json()["data"]
    uploaded = client.post(
        f"/api/courses/{course['id']}/documents",
        headers=teacher,
        json={"title": "第一章 测试模型", "doc_type": "md", "content": "V 模型把测试活动映射到开发各阶段，强调测试与开发同步进行。"},
    )
    assert uploaded.status_code == 201, uploaded.text
    doc_id = uploaded.json()["data"]["id"]
    reviewed = client.post(
        f"/api/documents/{doc_id}/review", headers=teacher, json={"decision": "approve"}
    )
    assert reviewed.status_code == 200, reviewed.text
    return course


def test_student_gap_feedback_and_teacher_resolution(client, ctx, admin):
    course = _teacher_course_with_doc(client, ctx)

    student = login(client, "s1")
    joined = client.post("/api/courses/join", headers=student, json={"code": course["invite_code"]})
    assert joined.status_code == 200, joined.text

    submitted = client.post(
        "/api/gaps",
        headers=student,
        json={
            "course_id": course["id"],
            "question": "老师课上说的探索性测试和脚本测试怎么区分？",
            "note": "课件里没有找到对比表",
        },
    )
    assert submitted.status_code == 201, submitted.text
    gap = submitted.json()["data"]
    assert gap["duplicate"] is False
    assert gap["course_name"] == "软件测试基础"

    duplicate = client.post(
        "/api/gaps",
        headers=student,
        json={"course_id": course["id"], "question": "老师课上说的探索性测试和脚本测试怎么区分？"},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["data"]["duplicate"] is True
    assert duplicate.json()["data"]["id"] == gap["id"]

    # A student who has not joined the enrolled course cannot submit gaps for it.
    outsider = login(client, "s2")
    denied = client.post(
        "/api/gaps",
        headers=outsider,
        json={"course_id": course["id"], "question": "越权反馈"},
    )
    assert denied.status_code == 403
    assert client.get("/api/teaching/gaps", headers=outsider).status_code == 403

    # Teachers only see gaps for their own courses.
    other_teacher = login(client, "t2")
    other_gaps = client.get("/api/teaching/gaps", headers=other_teacher)
    assert other_gaps.status_code == 200
    assert other_gaps.json()["data"]["gaps"] == []
    assert (
        client.post(f"/api/teaching/gaps/{gap['id']}/resolve", headers=other_teacher).status_code
        == 403
    )

    teacher = login(client, "t1")
    listed = client.get("/api/teaching/gaps", headers=teacher)
    assert listed.status_code == 200, listed.text
    data = listed.json()["data"]
    assert data["open_count"] == 1
    assert data["gaps"][0]["question"].startswith("老师课上说的探索性测试")
    assert data["gaps"][0]["student_id"] == "s1"
    assert data["gaps"][0]["note"] == "课件里没有找到对比表"
    assert data["gaps"][0]["course_name"] == "软件测试基础"

    resolved = client.post(f"/api/teaching/gaps/{gap['id']}/resolve", headers=teacher)
    assert resolved.status_code == 200, resolved.text
    after = client.get("/api/teaching/gaps", headers=teacher).json()["data"]
    assert after["open_count"] == 0
    assert after["gaps"][0]["status"] == "resolved"

    # Admin sees every gap as an overseer.
    headers_admin = login(client, "admin1")
    overseen = client.get("/api/teaching/gaps", headers=headers_admin)
    assert overseen.status_code == 200
    assert len(overseen.json()["data"]["gaps"]) == 1


class QuizGateway(FakeGateway):
    def __init__(self) -> None:
        super().__init__()
        self.last_messages: list[dict[str, str]] = []

    def chat(self, messages, provider, **kwargs):
        self.last_messages = messages
        payload = [
            {
                "question": "B+ 树为什么适合数据库索引？",
                "options": ["树高更低、磁盘 I/O 更少", "不支持范围查询", "只能存一个键", "不需要排序"],
                "answer_index": 0,
                "explanation": "B+ 树是多路平衡树，树高低，叶子节点链表支持范围扫描。",
                "source_index": 1,
            },
            {
                "question": "B+ 树的非叶子节点主要存放什么？",
                "options": ["完整数据记录", "索引键与子节点指针", "事务日志", "用户权限"],
                "answer_index": 1,
                "explanation": "非叶子节点只存索引键和指针，数据都在叶子节点。",
                "source_index": 1,
            },
            {
                "question": "B+ 树叶子节点之间通常如何组织？",
                "options": ["互不相关", "形成链表便于范围查询", "按哈希分布", "只存根节点"],
                "answer_index": 1,
                "explanation": "叶子节点通过指针相连，顺序扫描和范围查询高效。",
                "source_index": 1,
            },
        ]
        return "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"


def test_quiz_generation_grading_and_wrong_book(client, ctx, admin):
    ctx.gateway = QuizGateway()
    ctx.create_account("s1", PASSWORD, role="student", display_name="学生一")
    ctx.create_account("s2", PASSWORD, role="student", display_name="学生二")
    admin_headers = login(client, "admin1")
    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "QUIZ101", "name": "数据库原理", "term": "2026 秋", "visibility": "public"},
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["data"]["id"]
    uploaded = client.post(
        f"/api/courses/{course_id}/documents",
        headers=admin_headers,
        json={
            "title": "索引结构讲义",
            "doc_type": "md",
            "content": "数据库索引通常使用 B+ 树实现。B+ 树是多路平衡查找树，树高较低，能减少磁盘 I/O 次数；非叶子节点只存索引键与指针，所有数据存放在叶子节点，叶子节点通过指针相连，适合范围查询和排序。",
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    doc_id = uploaded.json()["data"]["id"]
    assert (
        client.post(
            f"/api/documents/{doc_id}/review", headers=admin_headers, json={"decision": "approve"}
        ).status_code
        == 200
    )

    student = login(client, "s1")
    joined = client.post("/api/courses/join", headers=student, json={"course_id": course_id})
    assert joined.status_code == 200, joined.text
    for kind, model in (("chat", "fake-chat"), ("embedding", "fake-embed")):
        made = client.post(
            "/api/settings/providers",
            headers=student,
            json={
                "name": f"我的{kind}",
                "kind": kind,
                "base_url": "https://api.example.com/v1",
                "api_key": "sk-test",
                "model": model,
            },
        )
        assert made.status_code == 201, made.text
    ws = client.post(
        "/api/workspaces",
        headers=student,
        json={"name": "数据库复习", "course_ids": [course_id], "include_timetable": False},
    )
    assert ws.status_code == 201, ws.text
    workspace_id = ws.json()["data"]["id"]

    generated = client.post(
        "/api/quizzes/generate",
        headers=student,
        json={"workspace_id": workspace_id, "topic": "B+ 树索引", "count": 3},
    )
    assert generated.status_code == 201, generated.text
    quiz = generated.json()["data"]
    quiz_id = quiz["id"]
    assert len(quiz["questions"]) == 3
    # Answers must not be leaked before submission.
    assert "answer_index" not in quiz["questions"][0]
    assert "explanation" not in quiz["questions"][0]
    assert quiz["questions"][0]["citation"]
    assert ctx.gateway.last_messages and "B+ 树索引" in ctx.gateway.last_messages[-1]["content"]

    listed = client.get(f"/api/quizzes?workspace_id={workspace_id}", headers=student)
    assert listed.status_code == 200, listed.text
    quizzes = listed.json()["data"]["quizzes"]
    assert len(quizzes) == 1 and quizzes[0]["attempts"] == 0

    submitted = client.post(
        f"/api/quizzes/{quiz_id}/submit",
        headers=student,
        json={"answers": [0, 0, 1]},
    )
    assert submitted.status_code == 200, submitted.text
    graded = submitted.json()["data"]
    assert graded["score"] == 2 and graded["total"] == 3
    assert [item["correct"] for item in graded["results"]] == [True, False, True]
    assert graded["results"][1]["answer_index"] == 1
    assert graded["results"][1]["explanation"].startswith("非叶子节点")
    assert graded["results"][1]["citation"]["document_title"] == "索引结构讲义"

    wrongs = client.get(f"/api/quizzes/wrongs?workspace_id={workspace_id}", headers=student)
    assert wrongs.status_code == 200, wrongs.text
    wrong_data = wrongs.json()["data"]
    assert wrong_data["count"] == 1
    assert wrong_data["wrongs"][0]["answer_index"] == 1
    assert wrong_data["wrongs"][0]["selected"] == 0
    assert wrong_data["wrongs"][0]["citation"]

    retry = client.post(
        f"/api/quizzes/{quiz_id}/submit",
        headers=student,
        json={"answers": [0, 0, 1]},
    )
    assert retry.status_code == 200
    after = client.get(f"/api/quizzes?workspace_id={workspace_id}", headers=student).json()["data"]["quizzes"][0]
    assert after["attempts"] == 2
    assert after["best_score"] == 2
    assert after["last_score"] == 2
    # Dedupe wrong questions across attempts.
    assert client.get(f"/api/quizzes/wrongs?workspace_id={workspace_id}", headers=student).json()["data"]["count"] == 1

    # Wrong-answer book is private to its owner.
    outsider = login(client, "s2")
    assert client.get("/api/quizzes/wrongs", headers=outsider).json()["data"]["wrongs"] == []
    denied = client.post(f"/api/quizzes/{quiz_id}/submit", headers=outsider, json={"answers": [0, 0, 0]})
    assert denied.status_code == 404


def test_quiz_requires_chat_provider_and_valid_model_output(client, ctx, admin):
    from smart_system.app.domain.rag.quiz import parse_quiz_payload

    with pytest.raises(ValueError):
        parse_quiz_payload("not json", [], 3)
    assert len(
        parse_quiz_payload(
            '[{"question":"Q","options":["A","B"],"answer_index":1,"explanation":"E","source_index":1}]',
            [{"course_name": "C", "document_title": "D", "snippet": "S"}],
            3,
        )
    ) == 1

    ctx.gateway = FakeGateway()
    ctx.create_account("s1", PASSWORD, role="student", display_name="学生一")
    student = login(client, "s1")
    ws = client.get("/api/workspaces", headers=student).json()["data"]["workspaces"][0]
    response = client.post(
        "/api/quizzes/generate",
        headers=student,
        json={"workspace_id": ws["id"], "topic": "", "count": 3},
    )
    assert response.status_code in (400, 422), response.text
    assert "对话模型" in response.json()["error"]["message"]
