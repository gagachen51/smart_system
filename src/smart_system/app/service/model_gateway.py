"""Model gateway: OpenAI-compatible chat/embedding + HTTP rerank providers.

Every user configures their own providers from the settings page.  No vendor is
hard-coded; DeepSeek, OpenAI, Qwen/DashScope, Zhipu, Moonshot, SiliconFlow,
Ollama and any OpenAI-compatible endpoint all use the same adapter.
"""

from __future__ import annotations

import json
import time
from typing import Any, Iterator

import httpx

from ..integrations.url_guard import validate_model_url

CONNECT_TIMEOUT_SECONDS = 5.0


class ModelCallError(RuntimeError):
    """Raised when an upstream model provider fails."""


def _normalize_base(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/embeddings", "/rerank", "/models"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    return url


def _headers(api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        return response.text[:300] or f"HTTP {response.status_code}"
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error)
        if error:
            return str(error)
        if payload.get("message"):
            return str(payload["message"])
    return response.text[:300]


class ModelGateway:
    def __init__(self, timeout_seconds: int = 60) -> None:
        self.timeout = timeout_seconds

    def _timeout(self) -> httpx.Timeout:
        return httpx.Timeout(connect=CONNECT_TIMEOUT_SECONDS, read=self.timeout, write=CONNECT_TIMEOUT_SECONDS, pool=CONNECT_TIMEOUT_SECONDS)

    def _extra(self, provider: dict[str, Any]) -> dict[str, Any]:
        raw = provider.get("extra") or {}
        return raw if isinstance(raw, dict) else {}

    def _url(self, provider: dict[str, Any], suffix: str) -> str:
        return validate_model_url(_normalize_base(provider["base_url"])) + suffix

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------
    def chat(
        self,
        messages: list[dict[str, str]],
        provider: dict[str, Any],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        extra = self._extra(provider)
        body: dict[str, Any] = {
            "model": provider["model"],
            "messages": messages,
            "stream": False,
            "temperature": temperature if temperature is not None else float(extra.get("temperature", 0.3)),
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        elif extra.get("max_tokens"):
            body["max_tokens"] = int(extra["max_tokens"])
        try:
            response = httpx.post(
                self._url(provider, "/chat/completions"),
                headers=_headers(provider.get("api_key", "")),
                json=body,
                timeout=self._timeout(),
                follow_redirects=False,
                trust_env=False,
            )
        except httpx.HTTPError as exc:
            raise ModelCallError(f"无法连接模型服务：{exc}") from exc
        if response.status_code >= 400:
            raise ModelCallError(f"模型服务返回 {response.status_code}：{_error_message(response)}")
        try:
            data = response.json()
            content = data["choices"][0]["message"].get("content") or ""
        except Exception as exc:
            raise ModelCallError("模型服务返回格式无法解析") from exc
        return str(content)

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        provider: dict[str, Any],
        *,
        temperature: float | None = None,
    ) -> Iterator[str]:
        extra = self._extra(provider)
        body: dict[str, Any] = {
            "model": provider["model"],
            "messages": messages,
            "stream": True,
            "temperature": temperature if temperature is not None else float(extra.get("temperature", 0.3)),
        }
        if extra.get("max_tokens"):
            body["max_tokens"] = int(extra["max_tokens"])
        try:
            with httpx.stream(
                "POST",
                self._url(provider, "/chat/completions"),
                headers=_headers(provider.get("api_key", "")),
                json=body,
                timeout=self._timeout(),
                follow_redirects=False,
                trust_env=False,
            ) as response:
                if response.status_code >= 400:
                    response.read()
                    raise ModelCallError(
                        f"模型服务返回 {response.status_code}：{_error_message(response)}"
                    )
                for raw_line in response.iter_lines():
                    line = raw_line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        payload = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = payload.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        yield str(content)
        except ModelCallError:
            raise
        except httpx.HTTPError as exc:
            raise ModelCallError(f"无法连接模型服务：{exc}") from exc

    # ------------------------------------------------------------------
    # Embedding
    # ------------------------------------------------------------------
    def embed(self, texts: list[str], provider: dict[str, Any]) -> list[list[float]]:
        if not texts:
            return []
        body: dict[str, Any] = {"model": provider["model"], "input": texts}
        extra = self._extra(provider)
        if extra.get("dimensions"):
            body["dimensions"] = int(extra["dimensions"])
        try:
            response = httpx.post(
                self._url(provider, "/embeddings"),
                headers=_headers(provider.get("api_key", "")),
                json=body,
                timeout=self._timeout(),
                follow_redirects=False,
                trust_env=False,
            )
        except httpx.HTTPError as exc:
            raise ModelCallError(f"无法连接向量模型服务：{exc}") from exc
        if response.status_code >= 400:
            raise ModelCallError(f"向量模型返回 {response.status_code}：{_error_message(response)}")
        try:
            data = response.json()
            rows = data["data"]
            ordered = sorted(rows, key=lambda row: row.get("index", 0))
            vectors = [list(map(float, row["embedding"])) for row in ordered]
        except Exception as exc:
            raise ModelCallError("向量模型返回格式无法解析") from exc
        if len(vectors) != len(texts) or any(not vector for vector in vectors):
            raise ModelCallError("向量模型返回数量与输入不一致")
        return vectors

    # ------------------------------------------------------------------
    # Rerank
    # ------------------------------------------------------------------
    def rerank(self, query: str, documents: list[str], provider: dict[str, Any]) -> list[float]:
        if not documents:
            return []
        body = {
            "model": provider["model"],
            "query": query,
            "documents": documents,
            "top_n": len(documents),
            "return_documents": False,
        }
        try:
            response = httpx.post(
                self._url(provider, "/rerank"),
                headers=_headers(provider.get("api_key", "")),
                json=body,
                timeout=self._timeout(),
                follow_redirects=False,
                trust_env=False,
            )
        except httpx.HTTPError as exc:
            raise ModelCallError(f"无法连接重排模型服务：{exc}") from exc
        if response.status_code >= 400:
            raise ModelCallError(f"重排模型返回 {response.status_code}：{_error_message(response)}")
        try:
            payload = response.json()
        except Exception as exc:
            raise ModelCallError("重排模型返回格式无法解析") from exc
        rows = payload.get("results") if isinstance(payload, dict) else None
        if rows is None and isinstance(payload, dict):
            rows = payload.get("data")
        scores = [0.0] * len(documents)
        if not isinstance(rows, list):
            raise ModelCallError("重排模型返回格式无法解析")
        for row in rows:
            if not isinstance(row, dict):
                continue
            index = row.get("index")
            score = row.get("relevance_score", row.get("score"))
            if isinstance(index, int) and 0 <= index < len(scores) and score is not None:
                scores[index] = float(score)
        return scores

    # ------------------------------------------------------------------
    # Connection test
    # ------------------------------------------------------------------
    def test(self, provider: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        kind = provider.get("kind")
        if kind == "chat":
            reply = self.chat([{"role": "user", "content": "ping"}], provider, max_tokens=8)
            detail = {"reply_preview": reply[:60]}
        elif kind == "embedding":
            vectors = self.embed(["ping"], provider)
            detail = {"dim": len(vectors[0])}
        elif kind == "rerank":
            scores = self.rerank("ping", ["ping", "unrelated text"], provider)
            detail = {"scores": [round(item, 4) for item in scores]}
        else:
            raise ModelCallError("未知的服务类型")
        return {"latency_ms": int((time.perf_counter() - started) * 1000), **detail}
