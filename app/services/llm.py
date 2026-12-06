"""D4：真 LLM 调用（非流式）。

按 D-003：先整段生成，再由路由层回放成 token 事件。
不走 openai SDK，直接 httpx 打 OpenAI 兼容的 /chat/completions。
"""
from __future__ import annotations

import httpx

from app.config import settings


class LLMError(RuntimeError):
    """LLM 调用失败：网络、鉴权、非 200、响应结构不对、空内容。"""


def _endpoint() -> str:
    return f"{settings.llm_base_url.rstrip('/')}/chat/completions"


async def generate_text(
    messages: list[dict],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    if not settings.llm_api_key:
        raise LLMError("LLM_API_KEY 为空")

    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": settings.llm_temperature,
        "max_tokens": settings.llm_max_tokens,
        "stream": False,
    }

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