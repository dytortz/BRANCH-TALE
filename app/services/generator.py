"""D5：把上下文变成「回放包」。

D5 起回放包只装「内容与路由结果」，不再装角色状态：
状态随分支走，缓存的是生成结果，两者放一起会跨分支串味。
{
  "text": str,
  "next_node_id": str | None,
  "degraded": bool,
  "reason": str | None,
}
"""
from __future__ import annotations

import logging

from app.config import settings
from app.services import llm, prompt

logger = logging.getLogger(__name__)

PENDING_TEXT = (
    "他做完这个动作，塔里的风停了一瞬。\n\n"
    "远处有人应了一声，像在叫一个很久没有人用过的名字。"
)


def make_packet(
    text: str,
    *,
    next_node_id: str | None = None,
    degraded: bool = False,
    reason: str | None = None,
) -> dict:
    return {
        "text": text,
        "next_node_id": next_node_id,
        "degraded": degraded,
        "reason": reason,
    }


async def produce_packet(
    *,
    premise: str,
    node_title: str,
    node_tail: str,
    choice_text: str,
) -> dict:
    if not settings.llm_api_key:
        return make_packet(PENDING_TEXT, degraded=True, reason="no_api_key")

    messages = prompt.build_messages(
        premise=premise,
        node_title=node_title,
        node_tail=node_tail,
        choice_text=choice_text,
    )
    try:
        text = await llm.generate_text(messages)
    except llm.LLMError as exc:
        logger.warning("LLM 调用失败，降级为占位文本：%s", exc)
        return make_packet(PENDING_TEXT, degraded=True, reason=str(exc)[:200])

    return make_packet(text)