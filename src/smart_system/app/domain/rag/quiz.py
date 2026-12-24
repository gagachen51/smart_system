"""Grounded quiz generation helpers (pure functions, no I/O).

自测题只依据当前 Agent 的课程检索片段生成，每题带出处；解析时对模型输出做
严格校验，任何结构不合规都明确失败而不是出坏题。
"""

from __future__ import annotations

import json
import re
from typing import Any

QUIZ_COUNT_MIN = 3
QUIZ_COUNT_MAX = 5


def build_quiz_messages(
    hits: list[dict[str, Any]],
    count: int,
    *,
    topic: str = "",
    workspace_name: str = "",
) -> list[dict[str, str]]:
    excerpts = []
    for index, hit in enumerate(hits[:6], start=1):
        title = hit.get("document_title") or "资料"
        course = hit.get("course_name") or "我的课程"
        text = str(hit.get("text") or "").strip().replace("\n", " ")[:900]
        excerpts.append(f"[{index}] 课程：{course}｜资料：{title}\n{text}")
    context = "\n\n".join(excerpts)
    system = (
        "你是一位严谨的课程助教。你只能依据提供的课程资料片段出题，"
        "不得引入资料之外的知识或编造事实。严格按要求输出 JSON，不要输出解释或 Markdown 代码块。"
    )
    user = (
        f"课程范围：{workspace_name or '当前学习 Agent'}\n"
        f"出题主题：{topic or '课程资料中的核心知识点'}\n"
        f"请依据下列资料片段出 {count} 道单项选择题：\n"
        "要求：\n"
        "1. 每题 4 个选项，且只有 1 个正确选项，干扰项要合理但不含糊；\n"
        "2. 每题附一句解析，说明为什么该选项正确；\n"
        "3. source_index 填写该题主要依据的资料片段编号（从 1 开始）；\n"
        "4. 输出严格 JSON 数组，格式："
        '[{"question":"题干","options":["选项A","选项B","选项C","选项D"],'
        '"answer_index":0,"explanation":"解析","source_index":1}]；answer_index 为正确选项下标（0-3）。\n\n'
        f"资料片段：\n{context}"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _clean_option(text: Any) -> str:
    value = str(text or "").strip()
    value = re.sub(r"^[A-Da-d][\.\、\)]\s*", "", value)
    return value.strip()


def parse_quiz_payload(
    raw: str, hits: list[dict[str, Any]], count: int
) -> list[dict[str, Any]]:
    text = str(raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end <= start:
        raise ValueError("模型未按 JSON 数组格式返回题目")
    try:
        payload = json.loads(text[start : end + 1])
    except ValueError as exc:
        raise ValueError("模型返回的题目不是合法 JSON") from exc
    if not isinstance(payload, list):
        raise ValueError("模型返回的题目结构不正确")

    questions: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        raw_options = item.get("options")
        if not question or not isinstance(raw_options, list):
            continue
        options = [_clean_option(option) for option in raw_options]
        options = [option for option in options if option]
        if len(options) < 2 or len(options) > 5:
            continue
        answer_index = item.get("answer_index")
        if not isinstance(answer_index, int) or not 0 <= answer_index < len(options):
            continue
        explanation = str(item.get("explanation") or "").strip()
        source_index = item.get("source_index")
        citation: dict[str, Any] | None = None
        if isinstance(source_index, int) and 1 <= source_index <= len(hits):
            hit = hits[source_index - 1]
            citation = {
                "course_name": hit.get("course_name") or "",
                "document_title": hit.get("document_title") or "资料",
                "snippet": hit.get("snippet") or str(hit.get("text") or "")[:200],
            }
        questions.append(
            {
                "question": question,
                "options": options,
                "answer_index": answer_index,
                "explanation": explanation,
                "source_index": source_index if isinstance(source_index, int) else None,
                "citation": citation,
            }
        )
        if len(questions) >= count:
            break
    if not questions:
        raise ValueError("没有解析出符合条件的题目，请重试")
    return questions


def public_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip answers before returning a quiz to the student UI."""
    return [
        {
            "question": item.get("question", ""),
            "options": list(item.get("options") or []),
            "citation": item.get("citation"),
        }
        for item in questions
    ]


def grade_quiz(
    questions: list[dict[str, Any]], answers: list[int | None]
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    score = 0
    for index, item in enumerate(questions):
        selected = answers[index] if index < len(answers) else None
        if not isinstance(selected, int) or not 0 <= selected < len(item.get("options") or []):
            selected = None
        ok = selected is not None and selected == item.get("answer_index")
        if ok:
            score += 1
        results.append(
            {
                "index": index,
                "selected": selected,
                "correct": ok,
                "answer_index": item.get("answer_index"),
                "explanation": item.get("explanation") or "",
                "citation": item.get("citation"),
            }
        )
    return {"score": score, "total": len(questions), "results": results}
