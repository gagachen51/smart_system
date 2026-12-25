"""Teacher course Agent, AI assignment loop, notifications, lecture PPT and courseware files tests."""

from __future__ import annotations

import io
import json

from tests.helpers import PASSWORD, login
from tests.test_agent_rag import FakeGateway, _configure_providers, _parse_sse
from tests.test_attachments import _docx_bytes

COURSE_DOC = (
    "死锁的四个必要条件是互斥条件、请求与保持条件、不可剥夺条件和循环等待条件。"
    "破坏其中任意一个条件即可预防死锁；按序申请资源可以破坏循环等待条件。"
)


class TeachingGateway(FakeGateway):
    """Deterministic gateway that answers teacher tools with structured payloads."""

    def __init__(self) -> None:
        super().__init__()
        self.chat_calls: list[list[dict[str, str]]] = []

    def chat(self, messages, provider, **kwargs):
        self.chat_calls.append(messages)
        system = messages[0].get("content", "")
        user = messages[-1].get("content", "")
        if "批改简答题" in system:
            marker = "待批改题目：\n"
            items = json.loads(user.split(marker, 1)[1]) if marker in user else []
            results = []
            for item in items:
                answer = str(item.get("student_answer") or "")
                points = float(item.get("points") or 10)
                if not answer:
                    results.append({"index": item["index"], "score": 0, "comment": "未作答。"})
                elif "互斥" in answer and "循环等待" in answer:
                    results.append({"index": item["index"], "score": points, "comment": "四个必要条件回答完整。"})
                else:
                    results.append({"index": item["index"], "score": round(points * 0.4, 1), "comment": "要点不完整，缺少部分条件。"})
            return json.dumps(results, ensure_ascii=False)
        if "备课助手" in system:
            return json.dumps(
                {
                    "title": "死锁与进程同步",
                    "subtitle": "操作系统 · 第 3 章",
                    "slides": [
                        {
                            "title": "课程导入：什么是死锁",
                            "bullets": ["两个进程互相等待对方资源", "没有外力介入将一直阻塞"],
                            "notes": "同学们好，今天我们学习死锁。先看一个生活中的例子：两个人各拿一双筷子的一端……",
                        },
                        {
                            "title": "死锁的四个必要条件",
                            "bullets": ["互斥条件", "请求与保持条件", "不可剥夺条件", "循环等待条件"],
                            "notes": "这四个条件必须同时成立才会发生死锁，缺一不可，因此破坏任意一个条件就可以预防死锁。",
                        },
                        {
                            "title": "小结与思考",
                            "bullets": ["破坏循环等待：按序申请资源", "思考：银行家算法属于哪种策略"],
                            "notes": "总结四个必要条件，并布置课后思考题，请同学们结合课件复习。",
                        },
                    ],
                },
                ensure_ascii=False,
            )
        if "教师助教" in system:
            return json.dumps(
                {
                    "title": "第 3 章 死锁 课后练习",
                    "instructions": "独立完成，不会的题目可以在作答页右侧向课程 Agent 提问。",
                    "questions": [
                        {
                            "type": "single",
                            "stem": "下列哪一项不属于死锁的必要条件？",
                            "options": ["互斥条件", "请求与保持条件", "时间片轮转", "循环等待条件"],
                            "answer_index": 2,
                            "explanation": "时间片轮转是进程调度算法，不属于死锁的四个必要条件。",
                            "source_index": 1,
                        },
                        {
                            "type": "single",
                            "stem": "破坏循环等待条件常用的方法是？",
                            "options": ["按序申请资源", "提高并发度", "增大时间片", "减少内存"],
                            "answer_index": 0,
                            "explanation": "按序申请资源可以破坏循环等待条件。",
                            "source_index": 1,
                        },
                        {
                            "type": "short",
                            "stem": "简述死锁的四个必要条件。",
                            "reference_answer": "互斥条件、请求与保持条件、不可剥夺条件和循环等待条件。",
                            "explanation": "答出四个必要条件即可得满分。",
                            "source_index": 1,
                        },
                    ],
                },
                ensure_ascii=False,
            )
        return "死锁的必要条件包括互斥、请求与保持、不可剥夺和循环等待 [1]。"


def _setup_course(client, ctx, *, with_students=True, publish_doc=True):
    ctx.gateway = TeachingGateway()
    for account_id, role in (("t1", "teacher"), ("s1", "student"), ("s2", "student")):
        ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)
    teacher = login(client, "t1")
    _configure_providers(client, teacher)
    created = client.post(
        "/api/teaching/courses",
        headers=teacher,
        json={"code": "OS201", "name": "操作系统", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert created.status_code == 201, created.text
    course = created.json()["data"]
    if publish_doc:
        doc = client.post(
            f"/api/courses/{course['id']}/documents",
            headers=teacher,
            json={"title": "第三章 死锁", "doc_type": "md", "content": COURSE_DOC},
        )
        assert doc.status_code == 201, doc.text
        approved = client.post(
            f"/api/documents/{doc.json()['data']['id']}/review",
            headers=teacher,
            json={"decision": "approve"},
        )
        assert approved.status_code == 200, approved.text
    if with_students:
        for account in ("s1", "s2"):
            student = login(client, account)
            joined = client.post("/api/courses/join", headers=student, json={"code": course["invite_code"]})
            assert joined.status_code == 200, joined.text
    return teacher, course


def _teacher_workspace(client, teacher):
    listed = client.get("/api/workspaces", headers=teacher)
    assert listed.status_code == 200, listed.text
    return listed.json()["data"]["workspaces"]


def _chat(client, headers, workspace_id, content):
    conv = client.post("/api/conversations", headers=headers, json={"workspace_id": workspace_id})
    assert conv.status_code == 201, conv.text
    conv_id = conv.json()["data"]["id"]
    response = client.post(
        f"/api/conversations/{conv_id}/messages/stream", headers=headers, json={"content": content}
    )
    assert response.status_code == 200, response.text
    events = _parse_sse(response.text)
    meta = [data for event, data in events if event == "meta"][0]
    done = [data for event, data in events if event == "done"][0]
    answer = "".join(data.get("content", "") for event, data in events if event == "delta")
    return meta, done, answer


def test_teacher_course_agent_is_one_per_course_and_restricted(client, ctx):
    teacher, course = _setup_course(client, ctx, with_students=False)
    workspaces = _teacher_workspace(client, teacher)
    assert len(workspaces) == 1
    workspace = workspaces[0]
    assert workspace["name"] == "操作系统"
    assert workspace["course_ids"] == [course["id"]]
    assert workspace["include_timetable"] is False

    # Teacher cannot create a cross-course Agent, cannot change courses, cannot delete it.
    created = client.post(
        "/api/workspaces", headers=teacher, json={"name": "跨课程", "course_ids": [course["id"]]}
    )
    assert created.status_code == 403
    changed = client.put(
        f"/api/workspaces/{workspace['id']}", headers=teacher, json={"course_ids": []}
    )
    assert changed.status_code == 403
    renamed = client.put(
        f"/api/workspaces/{workspace['id']}", headers=teacher, json={"name": "操作系统 · 教学"}
    )
    assert renamed.status_code == 200, renamed.text
    removed = client.delete(f"/api/workspaces/{workspace['id']}", headers=teacher)
    assert removed.status_code == 403

    # A second course gets its own Agent automatically.
    second = client.post(
        "/api/teaching/courses",
        headers=teacher,
        json={"code": "OS202", "name": "计算机网络", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert second.status_code == 201, second.text
    workspaces = _teacher_workspace(client, teacher)
    assert [item["name"] for item in workspaces] == ["操作系统 · 教学", "计算机网络"]
    assert all(len(item["course_ids"]) == 1 for item in workspaces)


def test_assignment_full_loop_from_teacher_agent_to_graded_report(client, ctx):
    teacher, course = _setup_course(client, ctx)
    teacher = login(client, "t1")
    workspace = _teacher_workspace(client, teacher)[0]

    # 1) Teacher asks the course Agent to generate an assignment.
    meta, done, answer = _chat(
        client, teacher, workspace["id"], "根据我的课件和讲稿，出一份本节课内容相关的练习作业"
    )
    assert meta["route"] == "assignment"
    assert meta["mode"] == "assignment"
    assert meta["meta"]["tool"] == "assignment_generate"
    assignment_id = meta["meta"]["assignment_id"]
    assert meta["meta"]["status"] == "draft"
    assert meta["meta"]["single_count"] == 2 and meta["meta"]["short_count"] == 1
    assert "作业草稿" in answer and "死锁" in answer
    assert done["meta"]["assignment_id"] == assignment_id
    gateway = ctx.gateway
    assert any("教师助教" in call[0]["content"] for call in gateway.chat_calls)

    # Draft is invisible to students and cannot be answered before publishing.
    student1 = login(client, "s1")
    listed = client.get("/api/assignments", headers=student1).json()["data"]
    assert listed["role"] == "student" and listed["assignments"] == []
    assert client.get(f"/api/assignments/{assignment_id}", headers=student1).status_code == 404

    # 2) Publish: only the course teacher can publish; enrolled students get notifications.
    assert client.post(f"/api/assignments/{assignment_id}/publish", headers=student1).status_code == 403
    teacher = login(client, "t1")
    published = client.post(f"/api/assignments/{assignment_id}/publish", headers=teacher)
    assert published.status_code == 200, published.text
    assert published.json()["data"]["notified"] == 2
    again = client.post(f"/api/assignments/{assignment_id}/publish", headers=teacher)
    assert again.json()["data"]["already_published"] is True

    student1 = login(client, "s1")
    inbox = client.get("/api/notifications", headers=student1).json()["data"]
    assert inbox["unread"] == 1
    notice = inbox["notifications"][0]
    assert notice["kind"] == "assignment" and "第 3 章 死锁 课后练习" in notice["title"]
    assert notice["link"]["assignment_id"] == assignment_id
    read = client.post(f"/api/notifications/{notice['id']}/read", headers=student1)
    assert read.json()["data"]["unread"] == 0

    # 3) Student views the assignment: answers/explanations are not exposed.
    listed = client.get("/api/assignments", headers=student1).json()["data"]["assignments"]
    assert len(listed) == 1 and listed[0]["attempt"] is None
    detail = client.get(f"/api/assignments/{assignment_id}", headers=student1).json()["data"]
    questions = detail["assignment"]["questions"]
    assert len(questions) == 3
    assert "answer_index" not in questions[0] and "explanation" not in questions[0]
    assert "reference_answer" not in questions[2]

    # 4) Student asks the course Agent while answering; usage is recorded.
    _configure_providers(client, student1)
    asked = client.post(
        f"/api/assignments/{assignment_id}/ask",
        headers=student1,
        json={"question": "死锁的四个必要条件是什么？", "question_index": 2},
    )
    assert asked.status_code == 200, asked.text
    asked_data = asked.json()["data"]
    assert asked_data["mode"] == "rag"
    assert "死锁" in asked_data["answer"]
    assert asked_data["citations"]
    assert asked_data["question_index"] == 2

    # 5) Submit: objective auto-graded, short answer pending, Agent usage snapshotted.
    submitted = client.post(
        f"/api/assignments/{assignment_id}/submit",
        headers=student1,
        json={
            "answers": [
                {"selected": 2},
                {"selected": 0},
                {"text": "互斥条件、请求与保持条件、不可剥夺条件和循环等待条件。"},
            ]
        },
    )
    assert submitted.status_code == 201, submitted.text
    submit_data = submitted.json()["data"]
    assert submit_data["status"] == "submitted"
    assert submit_data["agent_used"] is True and submit_data["agent_queries"] == 1
    assert submit_data["short_count"] == 1

    # No duplicate submission and no more Agent queries after submission.
    duplicate = client.post(
        f"/api/assignments/{assignment_id}/submit", headers=student1, json={"answers": []}
    )
    assert duplicate.status_code == 409
    late_ask = client.post(
        f"/api/assignments/{assignment_id}/ask",
        headers=student1,
        json={"question": "还能再问吗？"},
    )
    assert late_ask.status_code == 409

    # Student 2 answers one question wrong and skips the short answer.
    student2 = login(client, "s2")
    _configure_providers(client, student2)
    sub2 = client.post(
        f"/api/assignments/{assignment_id}/submit",
        headers=student2,
        json={"answers": [{"selected": 1}, {"selected": 0}, {"text": ""}]},
    )
    assert sub2.status_code == 201, sub2.text

    # Before grading, student sees submitted state without score.
    student1 = login(client, "s1")
    pending = client.get(f"/api/assignments/{assignment_id}", headers=student1).json()["data"]
    assert pending["my_attempt"]["status"] == "submitted"
    assert pending["my_attempt"]["score"] is None
    assert pending["my_attempt"]["results"] == []

    # Teacher received submission notifications.
    teacher = login(client, "t1")
    teacher_inbox = client.get("/api/notifications", headers=teacher).json()["data"]
    assert teacher_inbox["unread"] >= 2
    assert any(item["kind"] == "submission" for item in teacher_inbox["notifications"])

    # 6) Teacher asks the Agent to grade, aggregate wrong answers and write a report.
    meta, done, report_answer = _chat(
        client, teacher, workspace["id"], "帮我批改这些作业，并统计错题情况，生成讲解报告"
    )
    assert meta["route"] == "assignment"
    assert meta["meta"]["tool"] == "assignment_grade"
    assert meta["meta"]["graded_count"] == 2
    assert meta["meta"]["average_score"] > 0
    assert "批改与讲解报告" in report_answer
    assert "逐题错题统计" in report_answer
    assert "Agent 使用情况" in report_answer
    assert "第 1 题" in report_answer
    # Grading used the LLM path for short answers (system prompt mentions 批改简答题).
    assert any("批改简答题" in call[0]["content"] for call in gateway.chat_calls)

    # Student now sees score, per-question feedback and explanations.
    student1 = login(client, "s1")
    graded = client.get(f"/api/assignments/{assignment_id}", headers=student1).json()["data"]
    attempt = graded["my_attempt"]
    assert attempt["status"] == "graded" and attempt["score"] is not None
    assert attempt["score"] > 0
    results = attempt["results"]
    assert len(results) == 3
    assert results[0]["type"] == "single" and results[0]["correct"] is True
    assert results[2]["type"] == "short" and results[2]["score"] == 10
    assert "四个必要条件" in results[2]["comment"] or "回答完整" in results[2]["comment"]

    # Student 2 has a wrong single choice and a 0-point short answer.
    student2 = login(client, "s2")
    graded2 = client.get(f"/api/assignments/{assignment_id}", headers=student2).json()["data"]
    assert graded2["my_attempt"]["results"][0]["correct"] is False
    assert graded2["my_attempt"]["results"][2]["score"] == 0

    # Teacher detail/list exposes submissions and the saved report.
    teacher = login(client, "t1")
    teacher_detail = client.get(f"/api/assignments/{assignment_id}", headers=teacher).json()["data"]
    assert teacher_detail["role"] == "teacher"
    assert teacher_detail["assignment"]["submissions"] == 2
    assert "逐题错题统计" in teacher_detail["assignment"]["report_md"]
    assert teacher_detail["assignment"]["report_json"]["submissions"] == 2
    teacher_list = client.get("/api/assignments", headers=teacher).json()["data"]["assignments"]
    assert teacher_list[0]["submissions"] == 2 and teacher_list[0]["graded"] == 2
    assert teacher_list[0]["has_report"] is True

    # 7) Students outside the course cannot access the assignment.
    ctx.create_account("s3", PASSWORD, role="student", display_name="s3")
    outsider = login(client, "s3")
    assert client.get(f"/api/assignments/{assignment_id}", headers=outsider).status_code == 403
    assert (
        client.post(
            f"/api/assignments/{assignment_id}/ask", headers=outsider, json={"question": "你好"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/assignments/{assignment_id}/submit", headers=outsider, json={"answers": []}
        ).status_code
        == 403
    )
    assert client.get("/api/assignments", headers=outsider).json()["data"]["assignments"] == []
    assert client.get("/api/notifications", headers=outsider).json()["data"]["unread"] == 0


def test_teacher_lecture_ppt_generation_and_download(client, ctx):
    teacher, _course = _setup_course(client, ctx, with_students=False)
    workspace = _teacher_workspace(client, teacher)[0]
    meta, done, answer = _chat(
        client, teacher, workspace["id"], "根据我的课件和讲稿，生成一份明天上课用的 PPT 讲稿"
    )
    assert meta["route"] == "lecture"
    assert meta["mode"] == "lecture"
    assert meta["meta"]["tool"] == "lecture_generate"
    deck_id = meta["meta"]["deck_id"]
    assert meta["meta"]["slide_count"] == 3
    assert meta["meta"]["file_name"].endswith(".pptx")
    assert "PPT 讲稿" in answer and "死锁的四个必要条件" in answer
    assert done["meta"]["deck_id"] == deck_id

    # Download the real .pptx and verify structure + speaker notes.
    pptx_resp = client.get(f"/api/lecture-decks/{deck_id}/download", headers=teacher)
    assert pptx_resp.status_code == 200, pptx_resp.text
    assert pptx_resp.content[:2] == b"PK"
    assert "presentationml" in pptx_resp.headers["content-type"]
    assert ".pptx" in pptx_resp.headers["content-disposition"]
    from pptx import Presentation

    deck = Presentation(io.BytesIO(pptx_resp.content))
    assert len(deck.slides) == 4  # cover + 3 content slides
    notes = deck.slides[2].notes_slide.notes_text_frame.text
    assert "四个条件必须同时成立" in notes

    # Download the Markdown script as well.
    md_resp = client.get(f"/api/lecture-decks/{deck_id}/download?format=md", headers=teacher)
    assert md_resp.status_code == 200
    assert "# 死锁与进程同步" in md_resp.text
    assert "**讲稿**" in md_resp.text

    # Other accounts cannot download this deck.
    ctx.create_account("s9", PASSWORD, role="student", display_name="s9")
    other = login(client, "s9")
    assert client.get(f"/api/lecture-decks/{deck_id}/download", headers=other).status_code == 404

    # A normal knowledge question in the teacher course Agent still goes through RAG.
    teacher = login(client, "t1")
    meta2, _done2, _answer2 = _chat(
        client, teacher, workspace["id"], "死锁的四个必要条件是什么？"
    )
    assert meta2["route"] == "rag"


def test_teacher_tools_report_missing_providers_and_missing_materials(client, ctx):
    ctx.gateway = TeachingGateway()
    ctx.create_account("t1", PASSWORD, role="teacher", display_name="t1")
    teacher = login(client, "t1")
    created = client.post(
        "/api/teaching/courses",
        headers=teacher,
        json={"code": "OS301", "name": "编译原理", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert created.status_code == 201, created.text
    workspace = _teacher_workspace(client, teacher)[0]

    # Without chat/embedding providers: setup_required.
    meta, _done, answer = _chat(
        client, teacher, workspace["id"], "根据我的课件出一份练习作业"
    )
    assert meta["route"] == "setup_required"
    assert "对话模型" in answer

    # With providers but no published materials: refused with clear guidance.
    _configure_providers(client, teacher)
    meta2, _done2, answer2 = _chat(
        client, teacher, workspace["id"], "根据我的课件出一份练习作业"
    )
    assert meta2["route"] == "assignment" and meta2["mode"] == "refused"
    assert meta2["meta"]["error"] == "no_materials"
    assert "发布" in answer2

    # Grading with no assignment yet explains what to do first.
    meta3, _done3, answer3 = _chat(
        client, teacher, workspace["id"], "帮我批改作业并统计错题"
    )
    assert meta3["meta"]["tool"] == "assignment_grade"
    assert meta3["meta"]["error"] == "no_assignment"
    assert "还没有已发布的作业" in answer3


def test_courseware_file_upload_preview_and_download(client, ctx):
    teacher, course = _setup_course(client, ctx, with_students=False, publish_doc=False)
    student = login(client, "s1")
    joined = client.post("/api/courses/join", headers=student, json={"code": course["invite_code"]})
    assert joined.status_code == 200, joined.text

    teacher = login(client, "t1")
    docx_data = _docx_bytes(
        "第一章 死锁课件",
        "死锁的四个必要条件是互斥条件、请求与保持条件、不可剥夺条件和循环等待条件。",
    )
    uploaded = client.post(
        f"/api/courses/{course['id']}/documents/file",
        headers=teacher,
        files={
            "file": (
                "死锁课件.docx",
                docx_data,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"title": "第一章 死锁课件"},
    )
    assert uploaded.status_code == 201, uploaded.text
    doc = uploaded.json()["data"]
    assert doc["status"] == "pending_review"
    assert doc["has_file"] is True and doc["file_name"] == "死锁课件.docx"
    assert doc["file_size"] == len(docx_data)
    assert doc["chunk_count"] >= 1 and doc["char_count"] > 10

    # Unpublished file is invisible to students (404 on both read and download).
    student = login(client, "s1")
    assert client.get(f"/api/documents/{doc['id']}", headers=student).status_code == 404
    assert client.get(f"/api/documents/{doc['id']}/download", headers=student).status_code == 404

    # Publish, then students can preview parsed content and download the original file.
    teacher = login(client, "t1")
    approved = client.post(
        f"/api/documents/{doc['id']}/review", headers=teacher, json={"decision": "approve"}
    )
    assert approved.status_code == 200, approved.text
    student = login(client, "s1")
    detail = client.get(f"/api/documents/{doc['id']}", headers=student)
    assert detail.status_code == 200, detail.text
    assert "死锁的四个必要条件" in detail.json()["data"]["content"]
    assert detail.json()["data"]["file_name"] == "死锁课件.docx"

    listed = client.get(f"/api/courses/{course['id']}/documents", headers=student).json()["data"]
    assert listed["can_manage"] is False
    assert listed["documents"][0]["has_file"] is True
    assert listed["documents"][0]["file_size"] == len(docx_data)

    downloaded = client.get(f"/api/documents/{doc['id']}/download", headers=student)
    assert downloaded.status_code == 200
    assert downloaded.content == docx_data
    assert "attachment" in downloaded.headers["content-disposition"]
    assert "filename*=UTF-8''" in downloaded.headers["content-disposition"]
    inline = client.get(f"/api/documents/{doc['id']}/download?inline=1", headers=student)
    assert "inline" in inline.headers["content-disposition"]

    # Text-only documents download as generated Markdown.
    teacher = login(client, "t1")
    text_doc = client.post(
        f"/api/courses/{course['id']}/documents",
        headers=teacher,
        json={"title": "课程说明", "doc_type": "md", "content": "# 课程说明\n\n每周三上课。"},
    )
    assert text_doc.status_code == 201, text_doc.text
    text_id = text_doc.json()["data"]["id"]
    client.post(f"/api/documents/{text_id}/review", headers=teacher, json={"decision": "approve"})
    student = login(client, "s1")
    text_download = client.get(f"/api/documents/{text_id}/download", headers=student)
    assert text_download.status_code == 200
    assert "text/markdown" in text_download.headers["content-type"]
    assert "每周三上课" in text_download.text
    from urllib.parse import quote

    assert quote("课程说明.md") in text_download.headers["content-disposition"]

    # Non-managers cannot upload courseware files; unsupported/empty files are rejected.
    denied = client.post(
        f"/api/courses/{course['id']}/documents/file",
        headers=student,
        files={"file": ("a.txt", b"hello", "text/plain")},
    )
    assert denied.status_code == 403
    teacher = login(client, "t1")
    bad = client.post(
        f"/api/courses/{course['id']}/documents/file",
        headers=teacher,
        files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
    )
    assert bad.status_code == 422
    empty = client.post(
        f"/api/courses/{course['id']}/documents/file",
        headers=teacher,
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty.status_code == 422


def test_deleting_chunks_clears_stale_embedding_index(client, ctx):
    """Regression: deleting chunks must drop embedding_index rows so reused SQLite ids cannot inherit stale dims."""

    from datetime import datetime

    teacher, course = _setup_course(client, ctx, with_students=False)
    docs = client.get(f"/api/courses/{course['id']}/documents", headers=teacher).json()["data"]["documents"]
    document_id = int(docs[0]["id"])
    with ctx.engine(write=True) as engine:
        chunks = engine.repository.list_chunks(document_id)
        chunk_ids = [int(chunk.id) for chunk in chunks]
        assert chunk_ids
        engine.repository.upsert_embedding_index("document", chunk_ids[0], "p9:stale-embed", 32, datetime.now())
        assert engine.repository.embedding_states("document", chunk_ids)[chunk_ids[0]] == ("p9:stale-embed", 32)
        engine.repository.delete_chunks(document_id)
        assert engine.repository.embedding_states("document", chunk_ids) == {}
        engine.repository.insert_chunk(document_id, 0, "new chunk reusing an id", 24)
        reused = [int(chunk.id) for chunk in engine.repository.list_chunks(document_id)]
        assert engine.repository.embedding_states("document", reused) == {}


def test_deleting_chunks_clears_stale_embedding_index_secondary(client, ctx):
    """Regression: deleting chunks must drop embedding_index rows so reused SQLite ids cannot inherit stale dims."""

    from datetime import datetime

    teacher, course = _setup_course(client, ctx, with_students=False)
    docs = client.get(f"/api/courses/{course['id']}/documents", headers=teacher).json()["data"]["documents"]
    document_id = int(docs[0]["id"])
    with ctx.engine(write=True) as engine:
        chunks = engine.repository.list_chunks(document_id)
        chunk_ids = [int(chunk.id) for chunk in chunks]
        assert chunk_ids
        engine.repository.upsert_embedding_index("document", chunk_ids[0], "p9:stale-embed", 32, datetime.now())
        assert engine.repository.embedding_states("document", chunk_ids)[chunk_ids[0]] == ("p9:stale-embed", 32)
        engine.repository.delete_chunks(document_id)
        assert engine.repository.embedding_states("document", chunk_ids) == {}
        engine.repository.insert_chunk(document_id, 0, "new chunk reusing an id", 24)
        reused = [int(chunk.id) for chunk in engine.repository.list_chunks(document_id)]
        assert engine.repository.embedding_states("document", reused) == {}
