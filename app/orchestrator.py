"""D10：AI 起草编排。唯一串联者：load_context → 2 Agents 并行 → merge → Gate → persist。

ARCHITECTURE §2 的分层：Agent 不碰 DB；所有读写与持久化都在这里。
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import dataclass

from sqlmodel import Session

from app.agents import character, merge, plot
from app.agents.base import AgentResult
from app.config import settings
from app.models import AgentRun, Choice, Conflict, Node, Story
from app.services.snapshot import DEFAULT_CHARACTERS


@dataclass(frozen=True)
class DraftResult:
    node: Node | None
    gate: str
    conflicts: list[dict]
    runs: int
    degraded: bool
    reason: str | None = None


def _context(session: Session, node: Node, choice: Choice, facts: list[str]) -> dict:
    story = session.get(Story, node.story_id)
    return {
        "premise": story.premise if story else "",
        "node_title": node.title,
        "node_tail": (node.prewritten_content or "")[-600:],
        "choice_text": choice.text,
        "facts": facts,
        "characters": deepcopy(DEFAULT_CHARACTERS),
    }


def _store_run(session: Session, node: Node, result: AgentResult) -> AgentRun:
    run = AgentRun(
        story_id=node.story_id,
        node_id=node.id,
        agent_name=result.name,
        output_json=result.output,
        status=result.status,
        latency_ms=result.latency_ms,
        prompt_version=settings.prompt_version,
        model=settings.model_version,
        error=result.error,
    )
    session.add(run)
    return run


def _store_conflicts(
    session: Session, conflicts: list[dict], runs: dict[str, AgentRun]
) -> None:
    fallback = next(iter(runs.values()), None)
    for conflict in conflicts:
        run = runs.get(conflict.get("agent", ""), fallback)
        if run is None:
            continue
        session.add(
            Conflict(
                agent_run_id=run.id,
                severity=conflict["severity"],
                type=conflict["type"],
                dedup_key=conflict["dedup_key"],
                message=conflict["message"],
                evidence_json=conflict["evidence"],
            )
        )


async def draft_choice(
    session: Session,
    *,
    node: Node,
    choice: Choice,
    facts: list[str] | None = None,
) -> DraftResult:
    context = _context(session, node, choice, facts or [])

    plot_result, char_result = await asyncio.gather(
        plot.run(context), character.run(context)
    )

    conflicts = merge.merge_conflicts(
        plot_result.output.get("conflicts", []),
        char_result.output.get("conflicts", []),
    )
    decision = merge.gate(conflicts)

    runs = {
        plot_result.name: _store_run(session, node, plot_result),
        char_result.name: _store_run(session, node, char_result),
    }

    text = str(plot_result.output.get("text") or "").strip()
    if plot_result.status != "ok" or not text or decision == "degrade":
        _store_conflicts(session, conflicts, runs)
        session.commit()
        reason = (
            plot_result.error
            or ("冲突等级过高" if decision == "degrade" else "草稿为空")
        )
        return DraftResult(None, decision, conflicts, len(runs), True, reason)

    new_node = Node(
        story_id=node.story_id,
        chapter=node.chapter + 1,
        title=str(plot_result.output.get("title") or "AI 草稿").strip(),
        prewritten_content=text,
        status="needs_review" if decision == "review" else "draft",
        source="plot_agent",
    )
    session.add(new_node)
    session.commit()
    session.refresh(new_node)

    # 起草产物挂到这条选择上；状态是 draft/needs_review，读者仍然看不到（D8 过滤）
    for run in runs.values():
        run.node_id = new_node.id
        session.add(run)

    choice.next_node_id = new_node.id
    session.add(choice)

    _store_conflicts(session, conflicts, runs)
    session.commit()

    return DraftResult(new_node, decision, conflicts, len(runs), False)