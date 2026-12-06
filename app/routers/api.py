"""D4 真生成 + Memory 缓存。事件契约不变。

- 已发布的后继节点：回放预写正文，不生成、不缓存
- 断头选择：命中缓存 → meta.cached=true + 秒回放；未命中 → 先发 meta，再 await LLM
- 未配置 key / 调用失败：发 degraded 事件 + 占位文本，且不写缓存
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from app.config import settings
from app.db import get_session
from app.models import Choice, Node, Story
from app.services import cache, generator

router = APIRouter(prefix="/api", tags=["api"])


def sse(event: str, data: dict) -> str:
    """一帧 SSE。data 必须是单行 JSON。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _meta(choice_id: str, node_id: str, packet: dict, *, cached: bool) -> str:
    return sse("meta", {
        "choice_id": choice_id,
        "node_id": node_id,
        "next_node_id": packet["next_node_id"],
        "cached": cached,
        "degraded": packet["degraded"],
    })


async def _replay(packet: dict, *, delay: bool):
    """把回放包摊成 token 流。命中缓存时 delay=False，秒发。"""
    for ch in packet["text"]:
        yield sse("token", {"t": ch})
        if delay and settings.stream_delay_ms > 0:
            await asyncio.sleep(settings.stream_delay_ms / 1000)
    yield sse("state_update", {
        "characters": packet["characters"],
        "deltas": packet["deltas"],
    })
    yield sse("done", {
        "next_node_id": packet["next_node_id"],
        "snapshot_id": None,
    })


@router.get("/choose/{choice_id}")
async def choose(choice_id: str, session: Session = Depends(get_session)):
    choice = session.get(Choice, choice_id)
    if choice is None:
        raise HTTPException(status_code=404, detail="choice not found")

    node = session.get(Node, choice.node_id)
    story = session.get(Story, node.story_id) if node is not None else None

    choice_node_id = choice.node_id
    premise = story.premise if story else ""
    node_title = node.title if node else ""
    node_tail = (node.prewritten_content or "")[-600:] if node else ""
    choice_text = choice.text

    key = cache.cache_key(story.id if story else "", choice_node_id, choice_id)

    # 有已发布的后继：直接回放预写正文（不生成、不缓存）
    published = None
    if choice.next_node_id:
        nxt = session.get(Node, choice.next_node_id)
        if nxt is not None and nxt.status == "published":
            published = generator.make_packet(
                nxt.prewritten_content, next_node_id=nxt.id
            )

    async def gen():
        if published is not None:
            yield _meta(choice_id, choice_node_id, published, cached=False)
            async for frame in _replay(published, delay=True):
                yield frame
            return

        hit = cache.get(key)
        if hit is not None:
            yield _meta(choice_id, choice_node_id, hit, cached=True)
            async for frame in _replay(hit, delay=False):
                yield frame
            return

        # 未命中：先把 meta 发出去，前端立刻有骨架，再等模型
        skeleton = generator.make_packet(generator.PENDING_TEXT)
        yield _meta(choice_id, choice_node_id, skeleton, cached=False)

        packet = await generator.produce_packet(
            premise=premise,
            node_title=node_title,
            node_tail=node_tail,
            choice_text=choice_text,
        )
        if packet["degraded"]:
            yield sse("degraded", {"reason": packet["reason"] or "unknown"})
        else:
            cache.set(key, packet)

        async for frame in _replay(packet, delay=True):
            yield frame

    return StreamingResponse(
        gen(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )