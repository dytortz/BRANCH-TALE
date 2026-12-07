"""D15：写作计量与统计（成本为估算，不是账单）。

LLM 客户端没有解析 usage，所以用字符数近似 token：
中文大约 1 字 1 token，prompt 由章节上下文 + 正文粗估。
"""
from __future__ import annotations

from sqlmodel import Session, select

from app.config import settings
from app.models import AgentRun, Chapter, Conflict, Node

PROMPT_BASE_CHARS = 3000  # 章节上下文（圣经 + 前情摘要 + 事实）的经验值


def estimate_cost(prompt_chars: int, output_chars: int) -> float:
    cost = (
        prompt_chars * settings.llm_price_in_per_m
        + output_chars * settings.llm_price_out_per_m
    ) / 1_000_000
    return round(cost, 4)


def story_stats(session: Session, story_id: str) -> dict:
    chapters = session.exec(
        select(Chapter).where(Chapter.story_id == story_id).order_by(Chapter.number)
    ).all()
    written = [c for c in chapters if c.node_id]

    total_chars = 0
    cost = 0.0
    for chapter in written:
        node = session.get(Node, chapter.node_id)
        chars = len("".join((node.prewritten_content or "").split())) if node else 0
        total_chars += chars
        cost += estimate_cost(PROMPT_BASE_CHARS, chars)

    runs = session.exec(
        select(AgentRun).where(AgentRun.story_id == story_id)
    ).all()
    node_ids = [c.node_id for c in written]
    conflicts = (
        session.exec(
            select(Conflict).where(
                Conflict.agent_run_id.in_([r.id for r in runs])
            )
        ).all()
        if runs
        else []
    )

    return {
        "story_id": story_id,
        "chapters_planned": len(chapters),
        "chapters_written": len(written),
        "chars": total_chars,
        "avg_chars": round(total_chars / len(written)) if written else 0,
        "agent_runs": len(runs),
        "conflicts": len(conflicts),
        "total_latency_ms": sum(r.latency_ms for r in runs),
        "estimated_cost_rmb": round(cost, 4),
        "nodes": len(node_ids),
    }
