"""Agent workspace, settings providers, timetable and RAG SSE tests."""

from __future__ import annotations

import json
from datetime import datetime

from smart_system.app.domain.rag.text import HashEmbedder
from tests.helpers import PASSWORD, login


class FakeGateway:
    """Deterministic in-process gateway so tests never touch the network."""

    def __init__(self) -> None:
        self.embedder = HashEmbedder(dim=64)
        self.embed_calls = 0
        self.rerank_calls = 0

    def embed(self, texts, provider):
        self.embed_calls += 1
        return [self.embedder.embed(text) for text in texts]

    def rerank(self, query, documents, provider):
        self.rerank_calls += 1
        query_terms = set(query)
        return [float(len(query_terms & set(doc))) / (len(query_terms) or 1) for doc in documents]

    def stream_chat(self, messages, provider, **kwargs):
        yield "根据课程资料，需求分析是核心环节 [1]。"
        yield "\n\n建议结合讲义复习。"

    def chat(self, messages, provider, **kwargs):
        return "pong"

    def test(self, provider):
        return {"latency_ms": 1, "reply_preview": "ok"}


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        event = "message"
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        if data:
            events.append((event, json.loads(data)))
    return events


def _seed_courses(client, ctx):
    for account_id, role in (("t1", "teacher"), ("s1", "student"), ("s2", "student")):
        ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)
    created = []
    for code, name, content in (
        ("DB101", "数据库原理", "数据库索引通常使用 B+ 树实现，B+ 树所有数据都存储在叶子节点，叶子节点通过指针相连，适合范围查询和排序。"),
        ("DS101", "数据结构", "B+ 树是一种平衡多路查找树，常用于数据库索引。树的非叶子节点只存储索引，叶子节点存储数据并形成链表。"),
    ):
        admin = login(client, "admin1")
        course = client.post(
            "/api/courses",
            headers=admin,
            json={"code": code, "name": name, "term": "2026 春", "visibility": "enrolled"},
        )
        assert course.status_code == 201, course.text
        course_id = course.json()["data"]["id"]
        for account_id, relation in (("t1", "teacher"), ("s1", "student")):
            res = client.post(
                f"/api/courses/{course_id}/members",
                headers=admin,
                json={"account_id": account_id, "relation": relation},
            )
            assert res.status_code == 201, res.text
        teacher = login(client, "t1")
        doc = client.post(
            f"/api/courses/{course_id}/documents",
            headers=teacher,
            json={"title": f"{name}讲义", "doc_type": "md", "content": content},
        )
        assert doc.status_code == 201, doc.text
        doc_id = doc.json()["data"]["id"]
        review = client.post(
            f"/api/documents/{doc_id}/review", headers=teacher, json={"decision": "approve"}
        )
        assert review.status_code == 200, review.text
        created.append(course_id)
    return created


def _configure_providers(client, headers):
    chat = client.post(
        "/api/settings/providers",
        headers=headers,
        json={
            "name": "测试对话",
            "kind": "chat",
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test-secret-key",
            "model": "test-chat",
        },
    )
    assert chat.status_code == 201, chat.text
    embedding = client.post(
        "/api/settings/providers",
        headers=headers,
        json={
            "name": "测试向量",
            "kind": "embedding",
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test-secret-key",
            "model": "test-embed",
        },
    )
    assert embedding.status_code == 201, embedding.text
    return chat.json()["data"], embedding.json()["data"]


def test_provider_crud_masks_api_key_and_tests_connection(client, ctx):
    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    headers = login(client, "s1")
    ctx.gateway = FakeGateway()
    created = client.post(
        "/api/settings/providers",
        headers=headers,
        json={
            "name": "我的 DeepSeek",
            "kind": "chat",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "sk-1234567890abcd",
            "model": "deepseek-chat",
        },
    )
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["is_default"] is True
    assert data["has_api_key"] is True
    assert "sk-1234" not in json.dumps(data)
    assert data["api_key_hint"].endswith("abcd")

    listed = client.get("/api/settings/providers", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()["data"]["providers"]) == 1
    assert "sk-1234567890abcd" not in listed.text

    tested = client.post(f"/api/settings/providers/{data['id']}/test", headers=headers)
    assert tested.status_code == 200, tested.text
    assert tested.json()["data"]["reply_preview"] == "ok"

    updated = client.put(
        f"/api/settings/providers/{data['id']}",
        headers=headers,
        json={"model": "deepseek-reasoner", "is_default": True},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["model"] == "deepseek-reasoner"
    assert updated.json()["data"]["has_api_key"] is True

    deleted = client.delete(f"/api/settings/providers/{data['id']}", headers=headers)
    assert deleted.status_code == 200


def test_workspace_auto_default_notes_and_permissions(client, ctx, admin):
    course_ids = _seed_courses(client, ctx)
    headers = login(client, "s1")
    listed = client.get("/api/workspaces", headers=headers)
    assert listed.status_code == 200, listed.text
    workspaces = listed.json()["data"]["workspaces"]
    assert len(workspaces) == 1
    workspace = workspaces[0]
    assert workspace["name"] == "我的学习空间"
    assert set(workspace["course_ids"]) == set(course_ids)

    created = client.post(
        "/api/workspaces",
        headers=headers,
        json={"name": "数据库+数据结构", "course_ids": course_ids, "include_timetable": True},
    )
    assert created.status_code == 201, created.text
    ws_id = created.json()["data"]["id"]

    note = client.post(
        f"/api/workspaces/{ws_id}/notes",
        headers=headers,
        json={"title": "我的笔记", "content": "B+ 树在数据库中用于索引，支持范围查询。"},
    )
    assert note.status_code == 201, note.text
    assert note.json()["data"]["chunk_count"] >= 1

    outsider = login(client, "s2")
    forbidden = client.put(
        f"/api/workspaces/{ws_id}",
        headers=outsider,
        json={"name": "偷改"},
    )
    assert forbidden.status_code == 404


def test_timetable_crud_and_tomorrow_question(client, ctx):
    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    headers = login(client, "s1")
    # Tomorrow relative to the real clock used by the HTTP route.
    tomorrow = datetime.now().isoweekday() % 7 + 1
    entry = client.post(
        "/api/timetable",
        headers=headers,
        json={
            "course_name": "数据库原理",
            "weekday": tomorrow,
            "start_period": 1,
            "end_period": 2,
            "start_time": "08:00",
            "end_time": "09:40",
            "location": "教A101",
            "teacher": "张老师",
            "weeks": "1-16",
        },
    )
    assert entry.status_code == 201, entry.text
    ws = client.get("/api/workspaces", headers=headers).json()["data"]["workspaces"][0]
    conv = client.post(
        "/api/conversations",
        headers=headers,
        json={"workspace_id": ws["id"]},
    )
    assert conv.status_code == 201, conv.text
    conv_id = conv.json()["data"]["id"]
    streamed = client.post(
        f"/api/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "明天有什么课？"},
    )
    assert streamed.status_code == 200, streamed.text
    events = _parse_sse(streamed.text)
    meta = dict(events)["meta"]
    assert meta["route"] == "timetable"
    answer = "".join(data["content"] for event, data in events if event == "delta")
    assert "数据库原理" in answer
    assert "教A101" in answer


def test_rag_cross_course_answer_with_citations(client, ctx, admin):
    course_ids = _seed_courses(client, ctx)
    ctx.gateway = FakeGateway()
    headers = login(client, "s1")
    _configure_providers(client, headers)
    ws = client.post(
        "/api/workspaces",
        headers=headers,
        json={"name": "交叉学习", "course_ids": course_ids},
    )
    assert ws.status_code == 201, ws.text
    workspace_id = ws.json()["data"]["id"]
    conv = client.post("/api/conversations", headers=headers, json={"workspace_id": workspace_id})
    conv_id = conv.json()["data"]["id"]
    streamed = client.post(
        f"/api/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "B+ 树在数据库索引和数据结构里有什么特点？"},
    )
    assert streamed.status_code == 200, streamed.text
    events = _parse_sse(streamed.text)
    meta = dict(events)["meta"]
    assert meta["route"] == "rag"
    assert meta["mode"] == "rag"
    assert meta["citations"], "expected citations from workspace courses"
    assert {c["course_name"] for c in meta["citations"]} == {"数据库原理", "数据结构"}
    answer = "".join(data["content"] for event, data in events if event == "delta")
    assert "需求分析" in answer
    done = dict(events)["done"]
    assert done["message_id"]

    history = client.get(f"/api/conversations/{conv_id}/messages", headers=headers)
    assert history.status_code == 200
    messages = history.json()["data"]["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert len(messages[1]["citations"]) >= 2
    assert messages[1]["meta"]["hit_count"] >= 2


def test_rag_refuses_without_evidence_and_setup_required(client, ctx, admin):
    course_ids = _seed_courses(client, ctx)
    ctx.gateway = FakeGateway()
    headers = login(client, "s1")
    ws = client.get("/api/workspaces", headers=headers).json()["data"]["workspaces"][0]
    conv = client.post("/api/conversations", headers=headers, json={"workspace_id": ws["id"]})
    conv_id = conv.json()["data"]["id"]

    # No providers configured yet -> setup_required
    first = client.post(
        f"/api/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "B+ 树是什么？"},
    )
    assert first.status_code == 200
    first_meta = dict(_parse_sse(first.text))["meta"]
    assert first_meta["mode"] == "setup_required"
    assert set(first_meta["meta"]["missing"]) == {"chat", "embedding"}

    _configure_providers(client, headers)
    # Completely unrelated question -> refusal gate
    refused = client.post(
        f"/api/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "请帮我写一首关于春天的诗"},
    )
    assert refused.status_code == 200
    refused_events = _parse_sse(refused.text)
    refused_meta = dict(refused_events)["meta"]
    assert refused_meta["mode"] == "refused"
    assert refused_meta["citations"] == []
    answer = "".join(data["content"] for event, data in refused_events if event == "delta")
    assert "没有找到足够的依据" in answer


def test_spa_index_and_assets_are_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "知课" in response.text
    import re

    assets = re.findall(r'(/static/app/spa/assets/[^"\']+)', response.text)
    assert assets, "built SPA assets should be referenced by the index page"
    for asset in assets:
        res = client.get(asset)
        assert res.status_code == 200


def test_register_login_duplicate_and_weak_password(client, ctx):
    created = client.post(
        "/api/auth/register",
        json={
            "account": "new_student",
            "password": PASSWORD,
            "display_name": "新同学",
            "role": "student",
        },
    )
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["account"] == "new_student"
    assert data["role"] == "student"

    duplicate = client.post(
        "/api/auth/register",
        json={"account": "new_student", "password": PASSWORD, "display_name": "重复"},
    )
    assert duplicate.status_code == 409, duplicate.text

    weak = client.post(
        "/api/auth/register",
        json={"account": "weak_user", "password": "12345678", "display_name": "弱密码"},
    )
    assert weak.status_code == 422, weak.text
    assert weak.json()["error"]["code"] == "WEAK_PASSWORD"

    bad_account = client.post(
        "/api/auth/register",
        json={"account": "a", "password": PASSWORD},
    )
    assert bad_account.status_code == 422

    headers = login(client, "new_student")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["data"]["user"]["id"] == "new_student"
    assert me.json()["data"]["user"]["must_change_password"] is False


def test_custom_course_library_agent_and_rag_citations(client, ctx, admin):
    course_ids = _seed_courses(client, ctx)
    ctx.gateway = FakeGateway()
    headers = login(client, "s1")
    _configure_providers(client, headers)

    created = client.post(
        "/api/custom-courses",
        headers=headers,
        json={
            "name": "机器学习导论",
            "code": "ML001",
            "term": "2026 秋",
            "description": "课外自学课程",
            "content": "梯度下降是一种一阶优化算法，通过沿着负梯度方向迭代更新参数，使损失函数最小化。学习率决定每次参数更新的步长。",
        },
    )
    assert created.status_code == 201, created.text
    custom = created.json()["data"]
    assert custom["name"] == "机器学习导论"
    assert custom["content"]
    assert custom["chunk_count"] >= 1
    custom_id = custom["id"]

    library = client.get("/api/course-library", headers=headers)
    assert library.status_code == 200, library.text
    lib = library.json()["data"]
    assert {item["id"] for item in lib["official"]} == set(course_ids)
    assert [item["id"] for item in lib["custom"]] == [custom_id]

    updated = client.put(
        f"/api/custom-courses/{custom_id}",
        headers=headers,
        json={"description": "课外自学：优化算法", "content": "梯度下降通过迭代更新参数最小化损失函数；动量法可以加速收敛。"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["description"] == "课外自学：优化算法"
    assert updated.json()["data"]["chunk_count"] >= 1

    ws = client.post(
        "/api/workspaces",
        headers=headers,
        json={
            "name": "数据库 + 机器学习",
            "course_ids": [course_ids[0]],
            "custom_course_ids": [custom_id],
            "include_timetable": True,
        },
    )
    assert ws.status_code == 201, ws.text
    workspace = ws.json()["data"]
    assert workspace["custom_course_ids"] == [custom_id]
    assert [item["name"] for item in workspace["custom_courses"]] == ["机器学习导论"]

    conv = client.post(
        "/api/conversations", headers=headers, json={"workspace_id": workspace["id"]}
    )
    assert conv.status_code == 201, conv.text
    conv_id = conv.json()["data"]["id"]
    streamed = client.post(
        f"/api/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "梯度下降如何更新参数？"},
    )
    assert streamed.status_code == 200, streamed.text
    events = _parse_sse(streamed.text)
    meta = dict(events)["meta"]
    assert meta["route"] == "rag"
    assert meta["citations"], "expected citations from the custom course"
    custom_citations = [c for c in meta["citations"] if c["source_type"] == "custom"]
    assert custom_citations
    assert custom_citations[0]["course_name"] == "机器学习导论"
    assert custom_citations[0]["custom_chunk_id"]

    history = client.get(f"/api/conversations/{conv_id}/messages", headers=headers)
    assistant = [m for m in history.json()["data"]["messages"] if m["role"] == "assistant"][0]
    assert any(c["source_type"] == "custom" for c in assistant["citations"])

    outsider = login(client, "s2")
    denied = client.put(
        f"/api/custom-courses/{custom_id}",
        headers=outsider,
        json={"name": "偷改"},
    )
    assert denied.status_code == 404
    bad_ws = client.post(
        "/api/workspaces",
        headers=outsider,
        json={"name": "越权", "course_ids": [], "custom_course_ids": [custom_id]},
    )
    assert bad_ws.status_code == 403

    headers = login(client, "s1")
    deleted = client.delete(f"/api/custom-courses/{custom_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    library_after = client.get("/api/course-library", headers=headers).json()["data"]
    assert library_after["custom"] == []


def test_timetable_smart_parse_batch_and_excel(client, ctx):
    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    headers = login(client, "s1")

    parsed = client.post(
        "/api/timetable/parse",
        headers=headers,
        json={
            "text": "周一 1-2节 数据库原理 教A101 张老师 1-16周\n周三 3-4节 数据结构 教B203 李老师"
        },
    )
    assert parsed.status_code == 200, parsed.text
    data = parsed.json()["data"]
    assert data["count"] == 2
    assert data["entries"][0]["course_name"] == "数据库原理"
    assert data["entries"][0]["weekday"] == 1
    assert data["entries"][0]["start_period"] == 1
    assert data["entries"][0]["end_period"] == 2
    assert data["entries"][0]["location"] == "教A101"
    assert data["entries"][0]["teacher"] == "张老师"
    assert data["entries"][0]["weeks"] == "1-16"
    assert data["entries"][1]["weekday"] == 3

    grid = client.post(
        "/api/timetable/parse",
        headers=headers,
        json={
            "text": "节次\t星期一\t星期二\n1-2节\t数据库原理 教A101 张老师\t\n3-4节\t\t数据结构 教B203 李老师"
        },
    )
    assert grid.status_code == 200, grid.text
    grid_entries = grid.json()["data"]["entries"]
    assert len(grid_entries) == 2
    assert grid_entries[0]["weekday"] == 1 and grid_entries[0]["start_period"] == 1
    assert grid_entries[1]["weekday"] == 2 and grid_entries[1]["location"] == "教B203"

    saved = client.post(
        "/api/timetable/batch",
        headers=headers,
        json={"entries": data["entries"] + [data["entries"][0]]},
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["data"]["count"] == 2
    listed = client.get("/api/timetable", headers=headers).json()["data"]["entries"]
    assert len(listed) == 2
    assert {item["course_name"] for item in listed} == {"数据库原理", "数据结构"}

    # Detected timetable courses become suggestions in the course library.
    library = client.get("/api/course-library", headers=headers).json()["data"]
    assert set(library["timetable_suggestions"]) == {"数据库原理", "数据结构"}

    from io import BytesIO

    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["节次", "星期一", "星期二", "星期三"])
    sheet.append(["5-6节", "操作系统 教D101 陈老师", "", "计算机网络 教D202 赵老师"])
    buffer = BytesIO()
    workbook.save(buffer)
    uploaded = client.post(
        "/api/timetable/import",
        headers=headers,
        files={
            "file": (
                "课表.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert uploaded.status_code == 200, uploaded.text
    excel_data = uploaded.json()["data"]
    assert excel_data["source"] == "excel"
    assert {entry["course_name"] for entry in excel_data["entries"]} == {"操作系统", "计算机网络"}
    ops = [entry for entry in excel_data["entries"] if entry["course_name"] == "操作系统"][0]
    assert ops["weekday"] == 1 and ops["start_period"] == 5 and ops["location"] == "教D101"


def test_timetable_image_import_uses_ocr_and_vision_fallback(client, ctx, monkeypatch):
    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    headers = login(client, "s1")

    from smart_system.app.integrations import ocr as ocr_module

    monkeypatch.setattr(
        ocr_module,
        "ocr_image_bytes",
        lambda data: "节次\t星期一\t星期二\n1-2节\t数据库原理 教A101 张老师\t\n3-4节\t\t数据结构 教B203 李老师",
    )
    uploaded = client.post(
        "/api/timetable/import",
        headers=headers,
        files={"file": ("课表截图.png", b"fake-image-bytes", "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    data = uploaded.json()["data"]
    assert data["source"] == "ocr"
    assert {entry["course_name"] for entry in data["entries"]} == {"数据库原理", "数据结构"}
    assert data["entries"][0]["teacher"] == "张老师"

    # Without OCR result, a configured vision model is used as fallback.
    class VisionGateway(FakeGateway):
        def chat(self, messages, provider, **kwargs):
            content = messages[-1]["content"]
            assert isinstance(content, list) and content[1]["type"] == "image_url"
            return '```json\n[{"course_name":"线性代数","weekday":2,"start_period":1,"end_period":2,"location":"教B101","teacher":"周老师"}]\n```'

    ctx.gateway = VisionGateway()
    fake_provider = {
        "name": "视觉模型",
        "kind": "chat",
        "base_url": "https://api.example.com/v1",
        "model": "vision-test",
        "api_key": "sk-test",
        "extra": {"vision": True},
    }
    monkeypatch.setattr(
        "smart_system.app.service.timetable_import.TimetableImportService._chat_provider",
        lambda self, account_id: fake_provider,
    )
    uploaded2 = client.post(
        "/api/timetable/import",
        headers=headers,
        files={"file": ("课表截图.png", b"fake-image-bytes", "image/png")},
    )
    assert uploaded2.status_code == 200, uploaded2.text
    data2 = uploaded2.json()["data"]
    assert data2["source"] == "vision"
    assert data2["used_model"] is True
    assert data2["entries"][0]["course_name"] == "线性代数"
    assert data2["entries"][0]["weekday"] == 2


def test_week_expression_and_bell_schedule_helpers():
    from smart_system.app.domain.rag.academic import generate_bell_periods, parse_week_expression

    assert sorted(parse_week_expression("1-16", max_week=20)) == list(range(1, 17))
    assert sorted(parse_week_expression("第1-8周", max_week=20)) == list(range(1, 9))
    assert sorted(parse_week_expression("1-8周(单)", max_week=20)) == [1, 3, 5, 7]
    assert sorted(parse_week_expression("9-16周(双)", max_week=20)) == [10, 12, 14, 16]
    assert sorted(parse_week_expression("1-8周(单),9-16周(双)", max_week=20)) == [1, 3, 5, 7, 10, 12, 14, 16]
    assert sorted(parse_week_expression("1,3,5-7", max_week=20)) == [1, 3, 5, 6, 7]
    assert sorted(parse_week_expression("1-16周(除3,5)", max_week=20)) == [
        w for w in range(1, 17) if w not in {3, 5}
    ]
    assert sorted(parse_week_expression("单周", max_week=10)) == [1, 3, 5, 7, 9]
    assert sorted(parse_week_expression("双周", max_week=10)) == [2, 4, 6, 8, 10]
    assert sorted(parse_week_expression("每周", max_week=5)) == [1, 2, 3, 4, 5]
    assert sorted(parse_week_expression("", max_week=5)) == [1, 2, 3, 4, 5]
    assert sorted(parse_week_expression("详询教务处", max_week=5)) == [1, 2, 3, 4, 5]

    periods = generate_bell_periods(
        day_start="08:00",
        class_minutes=45,
        break_minutes=10,
        lunch_after_period=4,
        lunch_minutes=90,
        periods_per_day=8,
    )
    assert periods[0] == {"period": 1, "start": "08:00", "end": "08:45"}
    assert periods[1] == {"period": 2, "start": "08:55", "end": "09:40"}
    assert periods[3] == {"period": 4, "start": "10:45", "end": "11:30"}
    assert periods[4] == {"period": 5, "start": "13:00", "end": "13:45"}
    assert periods[7] == {"period": 8, "start": "15:45", "end": "16:30"}


def test_timetable_settings_and_week_aware_queries(client, ctx):
    from datetime import date, timedelta

    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    headers = login(client, "s1")

    initial = client.get("/api/timetable/settings", headers=headers)
    assert initial.status_code == 200, initial.text
    initial_data = initial.json()["data"]
    assert initial_data["term"] is None
    assert initial_data["bell"] is None
    assert len(initial_data["defaults"]["bell"]["periods"]) == 12
    assert initial_data["defaults"]["term"]["total_weeks"] == 20

    today = date.today()
    monday = today - timedelta(days=today.isoweekday() - 1)
    term_start = monday - timedelta(days=7)  # current week == 2
    saved = client.put(
        "/api/timetable/settings",
        headers=headers,
        json={
            "term": {
                "name": "2026 秋",
                "start_date": term_start.isoformat(),
                "total_weeks": 16,
                "week_offset": 0,
            },
            "bell": {
                "name": "本科作息",
                "day_start": "08:00",
                "class_minutes": 45,
                "break_minutes": 10,
                "lunch_after_period": 4,
                "lunch_minutes": 90,
                "periods_per_day": 12,
            },
        },
    )
    assert saved.status_code == 200, saved.text
    data = saved.json()["data"]
    assert data["term"]["start_date"] == term_start.isoformat()
    assert data["current_week"] == 2
    assert data["week_phase"] == "active"
    bell = data["bell"]
    assert bell["periods_per_day"] == 12
    assert bell["periods"][0] == {"period": 1, "start": "08:00", "end": "08:45"}
    assert bell["periods"][4] == {"period": 5, "start": "13:00", "end": "13:45"}
    assert bell["periods"][11]["end"] == "20:10"
    assert "defaults" in data

    bad_date = client.put(
        "/api/timetable/settings",
        headers=headers,
        json={"term": {"name": "坏日期", "start_date": "2026/09/07", "total_weeks": 16}},
    )
    assert bad_date.status_code in (400, 422)
    bad_lunch = client.put(
        "/api/timetable/settings",
        headers=headers,
        json={
            "bell": {
                "day_start": "08:00",
                "class_minutes": 45,
                "break_minutes": 10,
                "lunch_after_period": 12,
                "lunch_minutes": 90,
                "periods_per_day": 12,
            }
        },
    )
    assert bad_lunch.status_code == 422, bad_lunch.text

    tomorrow_weekday = today.isoweekday() % 7 + 1
    entries = [
        {"course_name": "数据库原理", "weekday": tomorrow_weekday, "start_period": 1, "end_period": 2, "weeks": "1-16", "location": "教A101", "teacher": "张老师"},
        {"course_name": "单周体育", "weekday": tomorrow_weekday, "start_period": 5, "end_period": 6, "weeks": "1周(单)", "location": "体育馆"},
        {"course_name": "双周英语", "weekday": tomorrow_weekday, "start_period": 5, "end_period": 6, "weeks": "2周(双)", "location": "教B202"},
    ]
    batch = client.post("/api/timetable/batch", headers=headers, json={"entries": entries})
    assert batch.status_code == 201, batch.text

    ws = client.get("/api/workspaces", headers=headers).json()["data"]["workspaces"][0]
    conv = client.post("/api/conversations", headers=headers, json={"workspace_id": ws["id"]})
    conv_id = conv.json()["data"]["id"]

    def ask(question: str):
        response = client.post(
            f"/api/conversations/{conv_id}/messages/stream",
            headers=headers,
            json={"content": question},
        )
        assert response.status_code == 200, response.text
        events = _parse_sse(response.text)
        meta = dict(events)["meta"]
        answer = "".join(data["content"] for event, data in events if event == "delta")
        return meta, answer

    meta, answer = ask("明天有什么课？")
    assert meta["route"] == "timetable"
    assert meta["meta"]["week"] == 2
    assert meta["meta"]["entries"] == 2
    assert "第 2 周" in answer
    assert "数据库原理" in answer and "08:00-09:40" in answer and "教A101" in answer
    assert "双周英语" in answer and "13:00-14:40" in answer
    assert "单周体育" not in answer

    meta, answer = ask("明天数据库原理几点上课？")
    assert meta["route"] == "timetable"
    assert "数据库原理" in answer and "08:00-09:40" in answer
    assert "双周英语" not in answer

    meta, answer = ask("这周有什么课？")
    assert meta["route"] == "timetable"
    assert meta["meta"]["tool"] == "timetable_week"
    assert "第 2 周课程安排" in answer
    assert "数据库原理" in answer and "双周英语" in answer
    assert "单周体育" not in answer

    meta, answer = ask("现在第几周？")
    assert meta["meta"]["tool"] == "schedule_info"
    assert "第 2 周" in answer and "2026 秋" in answer

    meta, answer = ask("午休多久？")
    assert "90 分钟" in answer and "11:30" in answer and "13:00" in answer

    meta, answer = ask("第5节几点上课？")
    assert "13:00" in answer and "13:45" in answer

    meta, answer = ask("一天几节课？")
    assert "12 节" in answer

    meta, answer = ask("一节课多久？")
    assert "45 分钟" in answer and "10 分钟" in answer

    # 学期结束后不再展示课程，且说明原因
    ended_start = monday - timedelta(days=30)
    ended = client.put(
        "/api/timetable/settings",
        headers=headers,
        json={"term": {"name": "已结束学期", "start_date": ended_start.isoformat(), "total_weeks": 2}},
    )
    assert ended.status_code == 200, ended.text
    assert ended.json()["data"]["week_phase"] == "ended"
    meta, answer = ask("明天有什么课？")
    assert meta["meta"]["entries"] == 0
    assert "不在本学期教学周内" in answer
    assert "数据库原理" not in answer

    _, answer = ask("现在第几周？")
    assert "共 2 周" in answer and "已" in answer


def test_timetable_queries_prompt_when_calendar_or_bell_missing(client, ctx):
    from datetime import date, timedelta

    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    headers = login(client, "s1")
    today = date.today()
    tomorrow_weekday = today.isoweekday() % 7 + 1
    entry = client.post(
        "/api/timetable",
        headers=headers,
        json={"course_name": "数据库原理", "weekday": tomorrow_weekday, "start_period": 1, "end_period": 2, "weeks": "1-16"},
    )
    assert entry.status_code == 201, entry.text
    ws = client.get("/api/workspaces", headers=headers).json()["data"]["workspaces"][0]
    conv_id = client.post("/api/conversations", headers=headers, json={"workspace_id": ws["id"]}).json()["data"]["id"]

    def ask(question: str) -> str:
        response = client.post(
            f"/api/conversations/{conv_id}/messages/stream",
            headers=headers,
            json={"content": question},
        )
        events = _parse_sse(response.text)
        return "".join(data["content"] for event, data in events if event == "delta")

    answer = ask("明天有什么课？")
    assert "数据库原理" in answer
    assert "尚未设置校历" in answer
    assert "尚未设置作息时间" in answer

    assert "还没有设置校历" in ask("现在第几周？")
    assert "还没有设置作息时间" in ask("午休多久？")



def test_onboarding_state_is_per_account_and_persists(client, ctx):
    ctx.create_account("s1", PASSWORD, role="student", display_name="S1")
    ctx.create_account("s2", PASSWORD, role="student", display_name="S2")
    headers = login(client, "s1")

    initial = client.get("/api/onboarding", headers=headers)
    assert initial.status_code == 200, initial.text
    data = initial.json()["data"]
    assert data == {"completed": False, "version": 0, "current_version": 1}

    completed = client.post(
        "/api/onboarding/complete", headers=headers, json={"action": "skipped"}
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["data"]["completed"] is True
    assert completed.json()["data"]["version"] == 1

    again = client.get("/api/onboarding", headers=headers)
    assert again.json()["data"]["completed"] is True

    with ctx.db.read() as conn:
        row = conn.execute(
            "SELECT tour_completed_version, tour_completed_at FROM account_profiles WHERE account_id = 's1'"
        ).fetchone()
    assert int(row["tour_completed_version"]) == 1
    assert row["tour_completed_at"]

    other_headers = login(client, "s2")
    other = client.get("/api/onboarding", headers=other_headers)
    assert other.json()["data"]["completed"] is False

    bad_action = client.post(
        "/api/onboarding/complete", headers=other_headers, json={"action": "dismissed"}
    )
    assert bad_action.status_code == 422
