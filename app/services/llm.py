"""D4：真 LLM 调用（非流式）。

按 D-003：先整段生成，再由路由层回放成 token 事件。
不走 openai SDK，直接 httpx 打 OpenAI 兼容的 /chat/completions。

D10.5：支持按调用覆盖 max_tokens / temperature。700 是「回放短文本」的默认值，
写一章 4000 字或规划 40 章大纲时必须显式放大，否则 JSON 会被截断。
"""
from __future__ import annotations

import httpx

from app.config import settings

MAX_TOKENS_CEILING = 8192


class LLMError(RuntimeError):
    """LLM 调用失败：网络、鉴权、非 200、响应结构不对、空内容。"""


def _endpoint() -> str:
    return f"{settings.llm_base_url.rstrip('/')}/chat/completions"


async def generate_text(
    messages: list[dict],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
    response_format: dict | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    if not settings.llm_api_key:
        raise LLMError("LLM_API_KEY 为空")

    limit = settings.llm_max_tokens if max_tokens is None else max_tokens
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": (
            settings.llm_temperature if temperature is None else temperature
        ),
        "max_tokens": max(1, min(int(limit), MAX_TOKENS_CEILING)),
        "stream": False,
    }
    if response_format is not None:
        payload["response_format"] = response_format

    try:
        async with httpx.AsyncClient(
            timeout=settings.llm_timeout_s,
            transport=transport,
        ) as client:
            resp = await client.post(
                _endpoint(),
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise LLMError(f"请求失败：{exc}") from exc

    if resp.status_code != 200:
        raise LLMError(f"HTTP {resp.status_code}: {resp.text[:200]}")

    try:
        data = resp.json()
        text = (data["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("响应结构不符合预期") from exc

    if not text:
        raise LLMError("模型返回空内容")
    return text
