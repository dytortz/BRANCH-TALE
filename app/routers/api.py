"""D9：真生成 + 缓存 + 世界事实检索。

- 请求上下文里建索引（幂等）并算好检索 query；
- 生成分支里检索 top_k 事实塞进 prompt；失败则按无检索继续；
- 缓存仍只存「文本 + 路由结果」，事实不进缓存（与分支无关，且可能被 D11 替换）。
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from app.config import settings
from app.db import get_session
from app.models import Choice, Node, Story
from app.services import cache, generator, rag, snapshot

logger = logging.getLogger(__name__)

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


async def _replay(
    packet: dict,
    *,
    characters: dict,
    deltas: list[dict],
    snapshot_id: str | None,
    delay: bool,
):
    for ch in packet["text"]:
        yield sse("token", {"t": ch})
        if delay and settings.stream_delay_ms > 0:
            await asyncio.sleep(settings.stream_delay_ms / 1000)
    yield sse("state_update", {
        "characters": characters,
        "deltas": deltas,
    })
    yield sse("done", {
        "next_node_id": packet["next_node_id"],
        "snapshot_id": snapshot_id,
    })


@router.get("/choose/{choice_id}")
async def choose(
    choice_id: str,
    request: Request,
    session: Session = Depends(get_session),
):
    choice = session.get(Choice, choice_id)
    if choice is None:
        raise HTTPException(status_code=404, detail="choice not found")

    node = session.get(Node, choice.node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="node not found")

    story = session.get(Story, node.story_id)
    story_id = story.id if story else ""
    premise = story.premise if story else ""
    node_title = node.title
    node_tail = (node.prewritten_content or "")[-600:]
    choice_text = choice.text

    # 分支：有 cookie 用 cookie，没有就地为当前节点开一条
    ensured = snapshot.ensure_branch(
        session, node.id, request.cookies.get(snapshot.COOKIE_NAME)
    )
    if ensured is None:
        raise HTTPException(status_code=404, detail="branch unavailable")
    branch_id, branch_snap = ensured

    characters = branch_snap.character_state_json or {}
    deltas: list[dict] = []
    snapshot_id: str | None = None

    # D9：建索引（幂等）；失败不影响生成
    try:
        rag.ensure_index(session, story_id)
    except Exception:
        logger.warning("事实索引建立失败，按无检索继续", exc_info=True)

    retrieval_query = f"{node_title} {choice_text} {node_tail[-200:]}"

    key = cache.cache_key(story_id, node.id, choice_id)

    # 有已发布的后继：当场追加一步快照（请求上下文里写库，秒级）
    published = None
    if choice.next_node_id:
        nxt = session.get(Node, choice.next_node_id)
        if nxt is not None and nxt.status == "published":
            published = generator.make_packet(
                nxt.prewritten_content, next_node_id=nxt.id
            )
            step, deltas = snapshot.record_step(
                session,
                parent=branch_snap,
                story_id=node.story_id,
                choice_id=choice.id,
                target_node_id=nxt.id,
            )
            characters = step.character_state_json
            snapshot_id = step.id

    async def gen():
        if published is not None:
            yield _meta(choice_id, node.id, published, cached=False)
            async for frame in _replay(
                published,
                characters=characters,
                deltas=deltas,
                snapshot_id=snapshot_id,
                delay=True,
            ):
                yield frame
            return

        hit = cache.get(key)
        if hit is not None:
            yield _meta(choice_id, node.id, hit, cached=True)
            async for frame in _replay(
                hit,
                characters=characters,
                deltas=[],
                snapshot_id=None,
                delay=False,
            ):
                yield frame
            return

        skeleton = generator.make_packet(generator.PENDING_TEXT)
        yield _meta(choice_id, node.id, skeleton, cached=False)

        facts: list[str] = []
        try:
            hits = rag.retrieve(story_id, retrieval_query)
            facts = [h.content for h in hits]
        except Exception:
            logger.warning("事实检索失败，按无检索继续", exc_info=True)

        packet = await generator.produce_packet(
            premise=premise,
            node_title=node_title,
            node_tail=node_tail,
            choice_text=choice_text,
            facts=facts,
        )
        if packet["degraded"]:
            yield sse("degraded", {"reason": packet["reason"] or "unknown"})
        else:
            cache.set(key, packet)

        async for frame in _replay(
            packet,
            characters=characters,
            deltas=[],
            snapshot_id=None,
            delay=True,
        ):
            yield frame

    response = StreamingResponse(
        gen(),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
    if request.cookies.get(snapshot.COOKIE_NAME) != branch_id:
        response.set_cookie(
            snapshot.COOKIE_NAME,
            branch_id,
            max_age=snapshot.COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
        )
    return response