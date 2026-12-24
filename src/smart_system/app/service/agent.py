"""Streaming Agent orchestration with SSE events."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Iterator

from ...core.errors import ValidationFailed
from ..domain.rag.prompt import build_followups
from .model_gateway import ModelCallError


def sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


class AgentService:
    def __init__(self, ctx: Any) -> None:
        self.ctx = ctx

    def prepare(
        self,
        account_id: str,
        conversation_id: int,
        content: str,
        *,
        ip: str = "",
        attachment_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        now = self.ctx.clock.now()
        try:
            with self.ctx.engine(write=True) as engine:
                return engine.prepare_chat(
                    account_id,
                    conversation_id,
                    content,
                    now=now,
                    ip=ip,
                    attachment_ids=attachment_ids or [],
                )
        except ModelCallError as exc:
            raise ValidationFailed(f"模型服务调用失败：{exc}", rule="MODEL-01") from exc

    def stream(self, prepared: dict[str, Any], *, account_id: str, ip: str = "") -> Iterator[str]:
        conversation_id = int(prepared["conversation"]["id"])
        route = prepared["route"]
        mode = prepared["mode"]
        citations = prepared.get("citations", [])
        meta = dict(prepared.get("meta") or {})
        yield sse(
            "meta",
            {
                "conversation_id": conversation_id,
                "title": prepared.get("title"),
                "workspace_id": prepared["workspace"]["id"],
                "route": route,
                "mode": mode,
                "citations": citations,
                "meta": meta,
                "user_message_id": prepared.get("user_message_id"),
            },
        )
        if route != "rag" or prepared.get("direct_answer"):
            answer = str(prepared.get("direct_answer") or "")
            for start in range(0, len(answer), 42):
                yield sse("delta", {"content": answer[start : start + 42]})
            saved = self._save(
                account_id,
                conversation_id,
                content=answer,
                mode=mode,
                meta=meta,
                citations=citations,
                ip=ip,
            )
            yield sse(
                "done",
                {
                    "message_id": saved["id"],
                    "title": saved["title"],
                    "mode": mode,
                    "citations": citations,
                    "meta": meta,
                    "followups": self._followups(prepared),
                },
            )
            return

        chunks: list[str] = []
        error_message = ""
        provider = prepared["chat_provider"]
        try:
            for delta in self.ctx.gateway.stream_chat(prepared["messages"], provider):
                if not delta:
                    continue
                chunks.append(delta)
                yield sse("delta", {"content": delta})
        except ModelCallError as exc:
            error_message = str(exc)
            meta["error"] = error_message
        except Exception as exc:  # defensive: never leave the stream without a done event
            error_message = str(exc)
            meta["error"] = error_message

        answer = "".join(chunks).strip()
        if not answer:
            answer = (
                "模型服务调用失败，请检查「设置」中的对话模型配置后重试。\n\n"
                f"错误信息：{error_message or '模型未返回内容'}"
            )
            mode = "error"
            for start in range(0, len(answer), 42):
                yield sse("delta", {"content": answer[start : start + 42]})
        saved = self._save(
            account_id,
            conversation_id,
            content=answer,
            mode=mode,
            meta=meta,
            citations=citations if mode != "error" else [],
            ip=ip,
        )
        yield sse(
            "done",
            {
                "message_id": saved["id"],
                "title": saved["title"],
                "mode": mode,
                "citations": citations if mode != "error" else [],
                "meta": meta,
                "followups": self._followups(prepared),
            },
        )

    def _save(
        self,
        account_id: str,
        conversation_id: int,
        *,
        content: str,
        mode: str,
        meta: dict[str, Any],
        citations: list[dict[str, Any]],
        ip: str,
    ) -> dict[str, Any]:
        with self.ctx.engine(write=True) as engine:
            return engine.finalize_turn(
                account_id,
                conversation_id,
                content=content,
                mode=mode,
                meta=meta,
                citations=citations,
                now=self.ctx.clock.now(),
                ip=ip,
            )

    @staticmethod
    def _followups(prepared: dict[str, Any]) -> list[str]:
        if prepared.get("route") == "timetable":
            tool = (prepared.get("meta") or {}).get("tool")
            if tool == "schedule_info":
                return ["明天有什么课？", "这周课表帮我列一下", "午休多久？"]
            return ["明天有什么课？", "这周课表帮我列一下", "现在第几周？"]
        if prepared.get("route") == "setup_required":
            return ["去设置中配置模型服务", "工作区里可以添加哪些课程？"]
        if prepared.get("route") == "assignment":
            tool = (prepared.get("meta") or {}).get("tool")
            if tool == "assignment_generate":
                return ["再帮我出一份更侧重应用的作业", "帮我批改这些作业并生成讲解报告"]
            if tool == "assignment_grade":
                return ["根据错题再出一份针对性练习", "根据课件生成一份 PPT 讲稿"]
            return ["根据我的课件出一份练习作业", "帮我批改这些作业并生成讲解报告"]
        if prepared.get("route") == "lecture":
            return ["再生成一份 6 页的复习版 PPT 讲稿", "根据课件出一份练习作业"]
        if prepared.get("mode") == "refused":
            return ["换一种说法再问一次", "当前工作区有哪些已发布的课程资料？"]
        citations = prepared.get("citations") or []
        return build_followups(prepared.get("question", ""), citations)


__all__ = ["AgentService", "sse"]
