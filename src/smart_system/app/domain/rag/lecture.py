"""教师教学工具：根据课程资料生成课堂 PPT 讲稿（纯函数，无 I/O）。"""

from __future__ import annotations

import json
import re
from typing import Any

from .assignment import (
    _GEN_WORDS,
    _LECTURE_WORDS,
    _citation_for,
    _strip_json,
    is_assignment_generate_intent,
    is_assignment_grade_intent,
)

DEFAULT_SLIDE_COUNT = 8
MAX_SLIDES = 15


def is_lecture_intent(text: str) -> bool:
    cleaned = str(text or "").strip()
    if not cleaned or is_assignment_grade_intent(cleaned) or is_assignment_generate_intent(cleaned):
        return False
    lowered = cleaned.lower()
    if not any(word in lowered for word in _LECTURE_WORDS):
        return False
    return any(word in cleaned for word in _GEN_WORDS)


def build_lecture_messages(
    hits: list[dict[str, Any]],
    *,
    course_name: str = "",
    request_text: str = "",
    slide_count: int = DEFAULT_SLIDE_COUNT,
) -> list[dict[str, str]]:
    excerpts = []
    for index, hit in enumerate(hits[:8], start=1):
        title = hit.get("document_title") or "资料"
        text = str(hit.get("text") or "").strip().replace("\n", " ")[:900]
        excerpts.append(f"[{index}] 资料：{title}\n{text}")
    context = "\n\n".join(excerpts)
    system = (
        "你是一位经验丰富的大学教师备课助手。你只能依据提供的课程资料设计课堂内容，"
        "不得编造资料之外的史实或数据。严格输出要求的 JSON，不要输出解释或 Markdown 代码块。"
    )
    user = (
        f"课程：{course_name or '课程'}\n"
        f"教师要求：{request_text or '根据我的课件和讲稿，生成一份上课用的 PPT 讲稿'}\n"
        f"请设计 {slide_count} 页左右的课堂 PPT 讲稿（含 1 页标题页），输出严格 JSON 对象：\n"
        '{"title":"PPT 标题","subtitle":"副标题（课程名 / 章节）","slides":['
        '{"title":"第 1 页标题","bullets":["要点1","要点2","要点3"],"notes":"这一页的讲稿，口语化，200-400 字"}, ...]}\n'
        "要求：\n"
        "1. 第 1 页为课程导入（提出问题 / 学习目标），中间按知识点递进，最后 1 页为小结与思考题；\n"
        "2. 每页 2-4 条要点（每条不超过 40 字），并配 150-400 字的课堂讲稿（可直接照着讲）；\n"
        "3. 内容必须依据下方课程资料，不要脱离资料自由发挥；\n"
        "4. 若资料较少，可围绕资料中的概念做展开式教学设计。\n\n"
        f"课程资料：\n{context}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _clean_bullet(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^[-•·\d]+[\.、\)]\s*", "", text)
    return text[:120]


def parse_lecture_payload(
    raw: str,
    hits: list[dict[str, Any]],
    *,
    course_name: str = "",
) -> dict[str, Any]:
    payload = _strip_json(raw, "{", "}")
    if not isinstance(payload, dict):
        raise ValueError("模型未按 JSON 对象返回 PPT 讲稿")
    raw_slides = payload.get("slides")
    if not isinstance(raw_slides, list):
        raise ValueError("模型返回的讲稿缺少 slides 列表")
    slides: list[dict[str, Any]] = []
    for entry in raw_slides:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title") or "").strip()[:80]
        bullets_raw = entry.get("bullets")
        if not isinstance(bullets_raw, list):
            bullets_raw = []
        bullets = [_clean_bullet(item) for item in bullets_raw]
        bullets = [item for item in bullets if item][:5]
        notes = str(entry.get("notes") or "").strip()[:2000]
        if not title and not bullets and not notes:
            continue
        slides.append({"title": title or f"第 {len(slides) + 1} 页", "bullets": bullets, "notes": notes})
        if len(slides) >= MAX_SLIDES:
            break
    if len(slides) < 2:
        raise ValueError("没有解析出足够的 PPT 页面，请重试")
    title = str(payload.get("title") or "").strip()[:80] or f"{course_name or '课程'} · 课堂讲稿"
    subtitle = str(payload.get("subtitle") or "").strip()[:120] or course_name or "课堂 PPT 讲稿"
    sources: list[str] = []
    for hit in hits[:6]:
        name = str(hit.get("document_title") or "").strip()
        if name and name not in sources:
            sources.append(name)
    return {"title": title, "subtitle": subtitle, "slides": slides, "sources": sources}


def lecture_markdown(deck: dict[str, Any]) -> str:
    lines = [f"# {deck.get('title', '课堂讲稿')}", "", f"> {deck.get('subtitle', '')}", ""]
    for index, slide in enumerate(deck.get("slides") or [], start=1):
        lines.append(f"## 第 {index} 页 · {slide.get('title', '')}")
        for bullet in slide.get("bullets") or []:
            lines.append(f"- {bullet}")
        notes = str(slide.get("notes") or "").strip()
        if notes:
            lines.append("")
            lines.append(f"**讲稿**：{notes}")
        lines.append("")
    sources = deck.get("sources") or []
    if sources:
        lines.append("---")
        lines.append("**参考课程资料**：" + "、".join(f"《{name}》" for name in sources))
    return "\n".join(lines).strip() + "\n"


__all__ = [
    "DEFAULT_SLIDE_COUNT",
    "build_lecture_messages",
    "is_lecture_intent",
    "lecture_markdown",
    "parse_lecture_payload",
]
