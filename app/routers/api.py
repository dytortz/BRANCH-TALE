"""D3 假 SSE：点选择 → 按字回放 → done。

今天不接 LLM：有 next_node 就回放它的正文；没有就回放一段占位文本。
D4 把 _stream_text 换成真实生成即可，事件契约不变。
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from app.config import settings
from app.db import get_session
from app.models import Choice, Node

router = APIRouter(prefix="/api", tags=["api"])

FAKE_PENDING_TEXT = (
    "他做完这个动作，塔里的风停了一瞬。\n\n"
    "远处有人应了一声，像在叫一个很久没有人用过的名字。"
)


def sse(event: str, data: dict) -> str:
    """一帧 SSE。data 必须是单行 JSON。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _stream_text(choice: Choice, session: Session) -> tuple[str, str | None]:
    if choice.next_node_id:
        node = session.get(Node, choice.next_node_id)
        if node is not None and node.status == "published":
            return node.prewritten_content, node.id
    return FAKE_PENDING_TEXT, None


@router.get("/choose/{choice_id}")
async def choose(choice_id: str, session: Session = Depends(get_session)):
    choice = session.get(Choice, choice_id)
    if choice is None:
        raise HTTPException(status_code=404, detail="choice not found")

    # 在请求上下文里把数据取完，生成器里不再碰 session
    choice_node_id = choice.node_id
    text, next_node_id = _stream_text(choice, session)

    async def gen():
        yield sse("meta", {
            "choice_id": choice_id,
            "node_id": choice_node_id,
            "next_node_id": next_node_id,
            "cached": False,
            "degraded": False,
        })
        for ch in text:
            yield sse("token", {"t": ch})
            if settings.stream_delay_ms > 0:
                await asyncio.sleep(settings.stream_delay_ms / 1000)
        yield sse("state_update", {
            "characters": {"守塔人": {"memory": "松动"}},
            "deltas": [{"field": "memory", "from": "残缺", "to": "松动"}],
        })
        yield sse("done", {"next_node_id": next_node_id, "snapshot_id": None})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )