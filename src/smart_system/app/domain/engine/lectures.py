"""教师教学工具：根据课程资料生成课堂 PPT 讲稿，并导出 .pptx / Markdown。"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from ....core.errors import NotFound, ValidationFailed
from ..content import fmt_ts
from ..rag.lecture import (
    DEFAULT_SLIDE_COUNT,
    build_lecture_messages,
    lecture_markdown,
    parse_lecture_payload,
)
from ...integrations.pptx_export import build_lecture_pptx
from .access import require_profile


def _safe_name(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(title or "课堂讲稿")).strip(" ._")
    return (cleaned or "课堂讲稿")[:60]


class LectureEngine:
    repository: Any
    audit: Any
    gateway: Any
    clock: Any

    def teacher_generate_lecture(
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
        chat_provider = self.provider_runtime(account_id, "chat")
        embedding_provider = self.provider_runtime(account_id, "embedding")
        missing = []
        if chat_provider is None:
            missing.append("chat")
        if embedding_provider is None:
            missing.append("embedding")
        if missing:
            names = {"chat": "对话模型（Chat）", "embedding": "向量模型（Embedding）"}
            answer = (
                "请先在「模型服务设置」中配置"
                + "、".join(names[item] for item in missing)
                + "服务，保存并设为默认后再生成 PPT 讲稿。"
            )
            return {
                **base,
                "route": "setup_required",
                "mode": "setup_required",
                "direct_answer": answer,
                "citations": [],
                "meta": {"missing": missing},
            }

        retrieval = self.retrieve(account_id, int(workspace["id"]), request_text, now=timestamp)
        hits = retrieval["hits"][:8]
        if not hits:
            return {
                **base,
                "route": "lecture",
                "mode": "refused",
                "direct_answer": (
                    "当前课程还没有可检索的已发布资料，暂时无法生成 PPT 讲稿。\n\n"
                    "请先在「教师工作台」上传并发布本课程的课件或讲稿，再让我根据资料生成课堂 PPT。"
                ),
                "citations": [],
                "meta": {"tool": "lecture_generate", "error": "no_materials", "course_id": int(course.id)},
            }

        messages = build_lecture_messages(
            hits,
            course_name=course.name,
            request_text=request_text,
            slide_count=DEFAULT_SLIDE_COUNT,
        )
        try:
            raw = self.gateway.chat(messages, chat_provider, temperature=0.5)
        except Exception as exc:
            raise ValidationFailed(f"讲稿生成模型调用失败：{exc}") from exc
        try:
            deck = parse_lecture_payload(raw, hits, course_name=course.name)
        except ValueError as exc:
            raise ValidationFailed(f"生成 PPT 讲稿失败：{exc}") from exc

        try:
            pptx_bytes = build_lecture_pptx(deck)
        except Exception as exc:  # pragma: no cover - defensive
            raise ValidationFailed(f"导出 PPTX 失败：{exc}") from exc
        file_name = f"{_safe_name(deck['title'])}.pptx"
        deck_id = self.repository.insert_lecture_deck(
            account_id,
            course_id=int(course.id),
            workspace_id=int(workspace["id"]),
            title=deck["title"],
            slides_json=json.dumps(deck, ensure_ascii=False),
            file_name=file_name,
            file_size=len(pptx_bytes),
            pptx_blob=pptx_bytes,
            now=timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="lecture.generate",
            target_type="lecture_deck",
            target_id=str(deck_id),
            details={
                "course_id": int(course.id),
                "slides": len(deck["slides"]),
                "size": len(pptx_bytes),
            },
            ip=ip,
            now=timestamp,
        )

        lines = [
            f"已根据课程资料生成课堂 PPT 讲稿 **《{deck['title']}》**（{deck['subtitle']}），共 **{len(deck['slides'])}** 页，含逐页讲稿。",
            "",
        ]
        for index, slide in enumerate(deck["slides"], start=1):
            lines.append(f"**第 {index} 页 · {slide['title']}**")
            for bullet in slide.get("bullets") or []:
                lines.append(f"- {bullet}")
            lines.append("")
        if deck.get("sources"):
            lines.append("参考课程资料：" + "、".join(f"《{name}》" for name in deck["sources"]))
            lines.append("")
        lines.append("可在下方卡片下载 **.pptx 文件**（含每页备注讲稿）或 **Markdown 讲稿**，直接用于上课。")

        return {
            **base,
            "route": "lecture",
            "mode": "lecture",
            "direct_answer": "\n".join(lines),
            "citations": self._citations_from_hits(hits[:4]),
            "meta": {
                "tool": "lecture_generate",
                "deck_id": deck_id,
                "title": deck["title"],
                "subtitle": deck["subtitle"],
                "slide_count": len(deck["slides"]),
                "file_name": file_name,
                "file_size": len(pptx_bytes),
                "course_id": int(course.id),
                "course_name": course.name,
                "created_at": fmt_ts(timestamp),
            },
        }

    def get_lecture_deck_download(
        self, account_id: str, deck_id: int, fmt: str = "pptx"
    ) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        row = self.repository.get_lecture_deck(int(deck_id))
        if row is None or row["account_id"] != account_id:
            raise NotFound("讲稿不存在")
        if str(fmt).lower() == "md":
            try:
                deck = json.loads(row["slides_json"])
            except (TypeError, ValueError):
                deck = {"title": row["title"], "slides": []}
            return {
                "filename": f"{_safe_name(row['title'])}.md",
                "mime": "text/markdown; charset=utf-8",
                "content": lecture_markdown(deck).encode("utf-8"),
            }
        return {
            "filename": row["file_name"] or f"{_safe_name(row['title'])}.pptx",
            "mime": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "content": bytes(row["pptx_blob"]),
        }
