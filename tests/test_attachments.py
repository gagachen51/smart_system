"""Chat attachment upload, parsing, conversation-scoped retrieval and ASR tests."""

from __future__ import annotations

import io
import os

from smart_system.app.integrations import file_parser
from tests.helpers import PASSWORD, login
from tests.test_agent_rag import FakeGateway, _configure_providers, _parse_sse


class RecorderGateway(FakeGateway):
    def __init__(self) -> None:
        super().__init__()
        self.last_messages: list[dict[str, str]] | None = None

    def stream_chat(self, messages, provider, **kwargs):
        self.last_messages = messages
        yield from super().stream_chat(messages, provider, **kwargs)


def _docx_bytes(*paragraphs: str) -> bytes:
    import docx

    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pptx_bytes(title: str, body: str) -> bytes:
    from pptx import Presentation

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = title
    slide.placeholders[1].text = body
    buffer = io.BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def _xlsx_bytes(rows: list[list[object]]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "成绩表"
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_bytes(text: str) -> bytes:
    stream = b"BT /F1 18 Tf 72 720 Td (" + text.encode("ascii") + b") Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return out


def _setup_student(client, ctx, account="s1", *, providers=True, gateway=None):
    ctx.create_account(account, PASSWORD, role="student", display_name=account)
    if gateway is not None:
        ctx.gateway = gateway
    headers = login(client, account)
    if providers:
        _configure_providers(client, headers)
    workspaces = client.get("/api/workspaces", headers=headers).json()["data"]["workspaces"]
    assert workspaces, "student should have a default workspace"
    workspace_id = workspaces[0]["id"]
    created = client.post("/api/conversations", headers=headers, json={"workspace_id": workspace_id})
    assert created.status_code == 201, created.text
    return headers, created.json()["data"]["id"]


def _upload(client, headers, conversation_id, filename, data, content_type="application/octet-stream"):
    return client.post(
        f"/api/conversations/{conversation_id}/attachments",
        headers=headers,
        files={"file": (filename, data, content_type)},
    )


def _ask(client, headers, conversation_id, content, attachment_ids=None):
    payload = {"content": content}
    if attachment_ids is not None:
        payload["attachment_ids"] = attachment_ids
    response = client.post(
        f"/api/conversations/{conversation_id}/messages/stream", headers=headers, json=payload
    )
    assert response.status_code == 200, response.text
    return _parse_sse(response.text)


def test_docx_attachment_is_retrieved_cited_and_isolated_per_conversation(client, ctx):
    gateway = RecorderGateway()
    headers, conv_id = _setup_student(client, ctx, gateway=gateway)

    uploaded = _upload(
        client,
        headers,
        conv_id,
        "操作系统复习.docx",
        _docx_bytes(
            "死锁产生的四个必要条件",
            "死锁的四个必要条件是互斥条件、请求与保持条件、不可剥夺条件和循环等待条件。",
        ),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert uploaded.status_code == 201, uploaded.text
    attachment = uploaded.json()["data"]
    assert attachment["kind"] == "docx"
    assert attachment["status"] == "ready"
    assert attachment["chunk_count"] >= 1
    assert attachment["text_chars"] > 30
    assert attachment["filename"] == "操作系统复习.docx"

    listed = client.get(f"/api/conversations/{conv_id}/attachments", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["data"]["attachments"]] == [attachment["id"]]

    events = _ask(
        client,
        headers,
        conv_id,
        "死锁的四个必要条件是什么？",
        attachment_ids=[attachment["id"]],
    )
    done = [data for event, data in events if event == "done"][0]
    assert done["mode"] == "rag"
    citations = done["citations"]
    assert citations and citations[0]["source_type"] == "attachment"
    assert citations[0]["document_title"] == "操作系统复习.docx"
    assert citations[0]["attachment_chunk_id"] is not None
    assert citations[0]["course_name"] == ""
    # The prompt fed to the chat model marks the attachment origin and includes its text.
    prompt = gateway.last_messages[-1]["content"]
    assert "对话附件" in prompt
    assert "互斥条件、请求与保持条件" in prompt

    history = client.get(f"/api/conversations/{conv_id}/messages", headers=headers).json()["data"]
    assert len(history["attachments"]) == 1
    user_message = [item for item in history["messages"] if item["role"] == "user"][0]
    assert user_message["meta"]["attachments"][0]["filename"] == "操作系统复习.docx"
    assistant = [item for item in history["messages"] if item["role"] == "assistant"][0]
    assert assistant["citations"][0]["source_type"] == "attachment"
    assert assistant["citations"][0]["attachment_chunk_id"] is not None

    # Another conversation cannot see or retrieve this conversation's attachment.
    other = client.post(
        "/api/conversations", headers=headers, json={"workspace_id": history["conversation"]["workspace_id"]}
    ).json()["data"]
    isolated = _ask(client, headers, other["id"], "死锁的四个必要条件是什么？")
    isolated_done = [data for event, data in isolated if event == "done"][0]
    assert isolated_done["mode"] == "refused"
    assert isolated_done["citations"] == []

    # Deleting the attachment removes it from retrieval immediately.
    removed = client.delete(
        f"/api/conversations/{conv_id}/attachments/{attachment['id']}", headers=headers
    )
    assert removed.status_code == 200, removed.text
    assert client.get(f"/api/conversations/{conv_id}/attachments", headers=headers).json()["data"]["attachments"] == []
    after_delete = _ask(client, headers, conv_id, "死锁的四个必要条件是什么？")
    assert [data for event, data in after_delete if event == "done"][0]["mode"] == "refused"


def test_all_document_formats_parse_into_chunks(client, ctx):
    headers, conv_id = _setup_student(client, ctx, account="s2", gateway=FakeGateway())
    samples = [
        (
            "课件.pptx",
            _pptx_bytes("进程调度", "时间片轮转算法按照就绪队列顺序为进程分配 CPU 时间片。"),
            "pptx",
            "时间片轮转",
        ),
        ("成绩.xlsx", _xlsx_bytes([["姓名", "绩点"], ["张三", 3.8]]), "xlsx", "绩点"),
        ("名单.csv", "姓名,专业\n李四,软件工程\n".encode("utf-8-sig"), "csv", "软件工程"),
        ("笔记.md", "# 平衡二叉树\n\nAVL 树通过旋转保持左右子树高度差不超过 1。".encode("utf-8"), "text", "平衡二叉树"),
        (
            "paper.pdf",
            _pdf_bytes("Binary search tree traversal visits every node once"),
            "pdf",
            "Binary search tree",
        ),
    ]
    for filename, data, kind, needle in samples:
        response = _upload(client, headers, conv_id, filename, data)
        assert response.status_code == 201, f"{filename}: {response.text}"
        payload = response.json()["data"]
        assert payload["kind"] == kind, filename
        assert payload["chunk_count"] >= 1, filename
        assert payload["text_chars"] > 0, filename
        with ctx.db.read() as conn:
            parsed = "\n".join(
                row["text"]
                for row in conn.execute(
                    "SELECT text FROM attachment_chunks WHERE attachment_id = ?",
                    (payload["id"],),
                ).fetchall()
            )
        assert needle in parsed, f"{filename}: expected {needle!r} in parsed text"

    listed = client.get(f"/api/conversations/{conv_id}/attachments", headers=headers).json()["data"]["attachments"]
    assert [item["filename"] for item in listed] == [sample[0] for sample in samples]

    # Each format's text is retrievable through the conversation attachments.
    answer = _ask(client, headers, conv_id, "AVL 树怎么保持平衡？")
    done = [data for event, data in answer if event == "done"][0]
    assert done["mode"] == "rag"
    assert any(item["source_type"] == "attachment" and item["document_title"] == "笔记.md" for item in done["citations"])


def test_attachment_upload_validation_and_permissions(client, ctx):
    headers, conv_id = _setup_student(client, ctx, account="s3", gateway=FakeGateway())
    ctx.create_account("s4", PASSWORD, role="student", display_name="s4")

    legacy = _upload(client, headers, conv_id, "old.doc", b"legacy word bytes")
    assert legacy.status_code == 422
    assert "另存为 .docx" in legacy.json()["error"]["message"]

    unknown = _upload(client, headers, conv_id, "virus.exe", b"MZ binary")
    assert unknown.status_code == 422
    assert "不支持的文件类型" in unknown.json()["error"]["message"]

    empty = _upload(client, headers, conv_id, "empty.txt", b"")
    assert empty.status_code == 422

    blank = _upload(client, headers, conv_id, "blank.txt", b"   \n\n  ")
    assert blank.status_code == 422
    assert "没有可提取的文字" in blank.json()["error"]["message"]

    oversized = _upload(client, headers, conv_id, "big.txt", b"a" * (file_parser.MAX_ATTACHMENT_BYTES + 1))
    assert oversized.status_code == 422
    assert "50MB" in oversized.json()["error"]["message"]

    # Cross-account access is rejected with 404 (never leaks existence).
    created = _upload(client, headers, conv_id, "备注.txt", "请记住下周实验课在周三下午。".encode("utf-8"))
    assert created.status_code == 201
    attachment_id = created.json()["data"]["id"]
    intruder = login(client, "s4")
    assert _upload(client, intruder, conv_id, "notes.txt", "x".encode()).status_code == 404
    assert client.get(f"/api/conversations/{conv_id}/attachments", headers=intruder).status_code == 404
    assert client.delete(f"/api/conversations/{conv_id}/attachments/{attachment_id}", headers=intruder).status_code == 404
    assert client.delete(f"/api/conversations/{conv_id}/attachments/{attachment_id}", headers=intruder).status_code == 404

    # Log back in as the owner to finish cleanup checks.
    owner = login(client, "s3")
    assert client.delete(f"/api/conversations/{conv_id}/attachments/{attachment_id}", headers=owner).status_code == 200
    assert client.delete(f"/api/conversations/{conv_id}/attachments/{attachment_id}", headers=owner).status_code == 404


def test_attachment_quota_limits_files_per_conversation(client, ctx):
    headers, conv_id = _setup_student(client, ctx, account="s5", gateway=FakeGateway())
    for index in range(12):
        response = _upload(client, headers, conv_id, f"note-{index}.txt", f"第 {index} 份课堂笔记内容".encode())
        assert response.status_code == 201, response.text
    blocked = _upload(client, headers, conv_id, "note-13.txt", "超出的附件".encode())
    assert blocked.status_code == 422
    assert "最多保留 12 个附件" in blocked.json()["error"]["message"]


def test_audio_attachment_is_transcribed_and_searchable(client, ctx, monkeypatch):
    headers, conv_id = _setup_student(client, ctx, account="s6", gateway=FakeGateway())

    class FakeSegment:
        def __init__(self, start: float, text: str) -> None:
            self.start = start
            self.text = text

    class FakeInfo:
        language = "zh"
        duration = 12.5

    class FakeModel:
        def __init__(self) -> None:
            self.paths: list[str] = []

        def transcribe(self, path, **kwargs):
            assert os.path.exists(path), "temp media file must exist during transcription"
            self.paths.append(path)
            assert kwargs.get("initial_prompt")
            return (
                iter(
                    [
                        FakeSegment(0.0, "今天我们复习快速排序。"),
                        FakeSegment(5.0, "快速排序的平均时间复杂度是 O(n log n)。"),
                    ]
                ),
                FakeInfo(),
            )

    fake_model = FakeModel()
    monkeypatch.setattr(file_parser, "_load_asr_model", lambda *args, **kwargs: fake_model)

    uploaded = _upload(client, headers, conv_id, "课堂录音.mp3", b"ID3-fake-mp3-bytes", "audio/mpeg")
    assert uploaded.status_code == 201, uploaded.text
    payload = uploaded.json()["data"]
    assert payload["kind"] == "audio"
    assert payload["chunk_count"] >= 1
    assert payload["detail"]["language"] == "zh"
    assert payload["detail"]["duration_seconds"] == 12
    assert fake_model.paths and not os.path.exists(fake_model.paths[0]), "temp file should be cleaned up"

    events = _ask(client, headers, conv_id, "快速排序的平均时间复杂度是多少？")
    done = [data for event, data in events if event == "done"][0]
    assert done["mode"] == "rag"
    assert done["citations"][0]["source_type"] == "attachment"
    assert done["citations"][0]["document_title"] == "课堂录音.mp3"

    # A video file goes through the same transcription path.
    video = _upload(client, headers, conv_id, "录屏.mp4", b"fake-mp4-bytes", "video/mp4")
    assert video.status_code == 201, video.text
    assert video.json()["data"]["kind"] == "video"


def test_audio_attachment_reports_asr_unavailable(client, ctx, monkeypatch):
    headers, conv_id = _setup_student(client, ctx, account="s7", gateway=FakeGateway())

    def broken(*args, **kwargs):
        raise ValueError("本地语音模型（tiny）加载失败，请检查网络")

    monkeypatch.setattr(file_parser, "_load_asr_model", broken)
    failed = _upload(client, headers, conv_id, "录音.mp3", b"fake", "audio/mpeg")
    assert failed.status_code == 422
    assert "语音模型" in failed.json()["error"]["message"]
    assert client.get(f"/api/conversations/{conv_id}/attachments", headers=headers).json()["data"]["attachments"] == []


def test_upload_without_embedding_provider_is_lazily_indexed_later(client, ctx):
    gateway = FakeGateway()
    headers, conv_id = _setup_student(client, ctx, account="s8", providers=False, gateway=gateway)
    uploaded = _upload(client, headers, conv_id, "要点.txt", "傅里叶变换可以把信号从时域转换到频域。".encode("utf-8"))
    assert uploaded.status_code == 201, uploaded.text

    # Configure providers afterwards: retrieval indexes attachment chunks on demand.
    _configure_providers(client, headers)
    events = _ask(client, headers, conv_id, "傅里叶变换的作用是什么？")
    done = [data for event, data in events if event == "done"][0]
    assert done["mode"] == "rag"
    assert done["citations"][0]["source_type"] == "attachment"
    assert done["citations"][0]["document_title"] == "要点.txt"
