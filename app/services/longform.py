"""D10.5：长篇流水线服务层。

- plan 部分：作者简报 + 规划结果落库（D10.5a）
- write 部分：章级写作 + 共情审校 + Gate + 建 Node + 回填章节（D10.5b）
"""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass

from sqlmodel import Session, select

from app.agents import critic, extractor, merge, planner, writer
from app.config import settings
from app.models import (
    AgentRun,
    Chapter,
    Choice,
    ChoiceEffect,
    Conflict,
    Ending,
    Node,
    Story,
    StoryBible,
    WorldFact,
)
from app.services import rag
from app.services import facts as facts_store
from app.services import quality
from app.services import states as states_store

logger = logging.getLogger(__name__)


class LongformError(RuntimeError):
    pass


def _check_brief(brief: dict) -> None:
    if not str(brief.get("title") or "").strip():
        raise LongformError("作品标题不能为空")
    endings = brief.get("endings") or []
    if not endings:
        raise LongformError("至少需要一个结局")
    keys = [str(e.get("key") or "").strip() for e in endings]
    if any(not key for key in keys):
        raise LongformError("每个结局都要有 key")
    if len(set(keys)) != len(keys):
        raise LongformError("结局 key 不能重复")


async def plan_story(brief: dict, *, chapter_count: int) -> dict:
    _check_brief(brief)
    return await planner.plan(brief, chapter_count=chapter_count)


def save_plan(session: Session, brief: dict, plan: dict) -> Story:
    """新作品 + 故事圣经 + 结局 + 章节大纲。同名作品直接报错，不覆盖。"""
    _check_brief(brief)
    title = str(brief["title"]).strip()
    existing = session.exec(select(Story).where(Story.title == title)).first()
    if existing is not None:
        raise LongformError(f"作品「{title}」已存在")

    story = Story(title=title, premise=str(brief.get("premise") or "").strip())
    session.add(story)
    session.flush()

    session.add(
        StoryBible(
            story_id=story.id,
            theme=str(brief.get("theme") or "").strip(),
            tone=str(brief.get("tone") or "").strip(),
            taboos=str(brief.get("taboos") or "").strip(),
            style_anchor=str(brief.get("style_anchor") or "").strip(),
        )
    )

    for ending in brief["endings"]:
        session.add(
            Ending(
                story_id=story.id,
                key=str(ending["key"]).strip(),
                title=str(ending.get("title") or ending["key"]).strip(),
                epitaph=str(ending.get("epitaph") or "").strip(),
                loses=str(ending.get("loses") or "").strip(),
                keeps=str(ending.get("keeps") or "").strip(),
            )
        )

    for chapter in _normalized_chapters(plan["chapters"]):
        session.add(
            Chapter(
                story_id=story.id,
                number=int(chapter["number"]),
                title=str(chapter["title"]),
                goal=str(chapter.get("goal") or ""),
                ending_key=str(chapter.get("ending_key") or ""),
            )
        )

    session.commit()
    session.refresh(story)
    return story


def _normalized_chapters(chapters: list[dict]) -> list[dict]:
    """共享章在前、结局章在后，并重新编号。

    模型常把结局章插在中间（如 48 章结局、49 章又回主线），
    会让第一个结局之后的分支全部不可达。
    """
    ordered = sorted(
        chapters, key=lambda c: (bool(c.get("ending_key")), int(c["number"]))
    )
    for index, chapter in enumerate(ordered, start=1):
        chapter["number"] = index
    return ordered


def story_plan(session: Session, story_id: str) -> dict | None:
    story = session.get(Story, story_id)
    if story is None:
        return None
    bible = session.get(StoryBible, story_id)
    endings = session.exec(
        select(Ending).where(Ending.story_id == story_id).order_by(Ending.created_at)
    ).all()
    chapters = session.exec(
        select(Chapter).where(Chapter.story_id == story_id).order_by(Chapter.number)
    ).all()
    return {
        "story": {"id": story.id, "title": story.title, "premise": story.premise},
        "bible": {
            "theme": bible.theme if bible else "",
            "tone": bible.tone if bible else "",
            "taboos": bible.taboos if bible else "",
            "style_anchor": bible.style_anchor if bible else "",
        },
        "endings": [
            {
                "key": e.key,
                "title": e.title,
                "epitaph": e.epitaph,
                "loses": e.loses,
                "keeps": e.keeps,
                "status": e.status,
            }
            for e in endings
        ],
        "chapters": [
            {
                "number": c.number,
                "title": c.title,
                "goal": c.goal,
                "ending_key": c.ending_key,
                "status": c.status,
            }
            for c in chapters
        ],
    }


# ---------- D10.5b：章级写作 ----------


@dataclass(frozen=True)
class WriteResult:
    node: Node | None
    gate: str
    scores: dict
    conflicts: list[dict]
    runs: int
    degraded: bool
    reason: str | None = None


def _chapter_context(session: Session, story: Story, chapter: Chapter) -> dict:
    bible = session.get(StoryBible, story.id)
    previous = session.exec(
        select(Chapter).where(
            Chapter.story_id == story.id,
            Chapter.number == chapter.number - 1,
        )
    ).first()
    prev_state = states_store.previous_state(session, story.id, chapter.number)
    return {
        "theme": bible.theme if bible else "",
        "tone": bible.tone if bible else "",
        "taboos": bible.taboos if bible else "",
        "style_anchor": bible.style_anchor if bible else "",
        "chapter_number": chapter.number,
        "chapter_title": chapter.title,
        "chapter_goal": chapter.goal,
        "previous_summary": previous.summary if previous else "",
        "facts": [],
        "characters": {},
        "open_foreshadows": [
            f.note for f in facts_store.open_foreshadows(session, story.id)
        ],
        "previous_state": (
            states_store.state_digest(prev_state) if prev_state else ""
        ),
        "banned_sentences": _banned_sentences(
            session, story.id, exclude_node_id=chapter.node_id
        ),
    }


def _banned_sentences(
    session: Session,
    story_id: str,
    *,
    exclude_node_id: str | None = None,
    limit: int | None = None,
) -> list[str]:
    """跨章句台账：统计已写章节里出现过的句子，供写作时禁用。

    prompt 只展示最高频的少量句子，但检查用完整集合。
    """
    counts: Counter[str] = Counter()
    chapters = session.exec(
        select(Chapter).where(Chapter.story_id == story_id)
    ).all()
    for chapter in chapters:
        if not chapter.node_id:
            continue
        if exclude_node_id and chapter.node_id == exclude_node_id:
            continue
        node = session.get(Node, chapter.node_id)
        if node is None:
            continue
        counts.update(quality.sentences(node.prewritten_content))
    rows = counts.most_common(limit) if limit else counts.most_common()
    return [sentence for sentence, _ in rows]


def _store_run(session: Session, story: Story, result, node_id: str = "") -> AgentRun:
    run = AgentRun(
        story_id=story.id,
        node_id=node_id,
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


def _store_conflicts(session: Session, conflicts: list[dict], runs: dict) -> None:
    session.flush()
    fallback = next(iter(runs.values()), None)
    for conflict in conflicts:
        if conflict.get("severity") not in merge.SEVERITY_ORDER:
            continue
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


async def write_chapter(
    session: Session,
    story_id: str,
    number: int,
    *,
    target_words: int = 4000,
    force: bool = False,
) -> WriteResult:
    """生成一章：writer → critic → Gate → 建 Node 并回填章节。"""
    story = session.get(Story, story_id)
    if story is None:
        raise LongformError("作品不存在")

    chapter = session.exec(
        select(Chapter).where(
            Chapter.story_id == story_id, Chapter.number == number
        )
    ).first()
    if chapter is None:
        raise LongformError(f"没有第 {number} 章")
    if chapter.node_id and not force:
        raise LongformError(f"第 {number} 章已经写过（要重写加 --force）")

    context = _chapter_context(session, story, chapter)
    try:
        rag.ensure_index(session, story_id)
        query = f"{chapter.title} {chapter.goal}"
        context["facts"] = [hit.content for hit in rag.retrieve(story_id, query)]
    except Exception:
        context["facts"] = []

    writer_result = await writer.run(context, target_words=target_words)
    if writer_result.status != "ok":
        runs = {writer_result.name: _store_run(session, story, writer_result)}
        session.commit()
        return WriteResult(
            None, "degrade", {}, [], len(runs), True, writer_result.error
        )

    text = writer_result.output["text"]
    critic_result = await critic.run(context, text)

    if critic_result.status == "ok":
        scores = critic_result.output.get("scores", {})
        conflicts = critic_result.output.get("conflicts", [])
        summary = str(critic_result.output.get("summary") or "")
        decision = merge.gate(conflicts)
    else:
        scores = {}
        conflicts = []
        summary = text[:180]
        decision = "review"
        conflicts.append(
            {
                "severity": "mid",
                "type": "critic_failed",
                "message": "共情审校失败，转人工",
                "evidence": {},
                "dedup_key": "critic:failed",
                "agent": "critic",
            }
        )

    runs = {
        writer_result.name: _store_run(session, story, writer_result),
        critic_result.name: _store_run(session, story, critic_result),
    }

    if decision == "degrade":
        _store_conflicts(session, conflicts, runs)
        session.commit()
        return WriteResult(
            None, decision, scores, conflicts, len(runs), True, "共情评分过低"
        )

    node = Node(
        story_id=story_id,
        chapter=number,
        title=chapter.title,
        prewritten_content=text,
        status="needs_review" if decision == "review" else "draft",
        source="plot_agent",
    )
    session.add(node)
    session.commit()
    session.refresh(node)

    for run in runs.values():
        run.node_id = node.id
        session.add(run)

    chapter.node_id = node.id
    chapter.summary = summary
    chapter.status = "written"
    session.add(chapter)

    if chapter.ending_key:
        ending = session.exec(
            select(Ending).where(
                Ending.story_id == story_id, Ending.key == chapter.ending_key
            )
        ).first()
        if ending is not None and ending.node_id != node.id:
            ending.node_id = node.id
            session.add(ending)

    _store_conflicts(session, conflicts, runs)
    session.commit()

    try:
        await _extract_chapter(session, story, chapter, text, node.id)
    except Exception:
        logger.warning("事实抽取失败，跳过本章", exc_info=True)

    wire_choices(session, story_id)

    return WriteResult(node, decision, scores, conflicts, len(runs), False)


def chapters_overview(session: Session, story_id: str) -> list[dict]:
    chapters = session.exec(
        select(Chapter).where(Chapter.story_id == story_id).order_by(Chapter.number)
    ).all()
    rows: list[dict] = []
    for chapter in chapters:
        node = session.get(Node, chapter.node_id) if chapter.node_id else None
        rows.append(
            {
                "id": chapter.id,
                "number": chapter.number,
                "title": chapter.title,
                "goal": chapter.goal,
                "status": chapter.status,
                "ending_key": chapter.ending_key,
                "summary": chapter.summary,
                "node_id": chapter.node_id,
                "chars": (
                    len("".join((node.prewritten_content or "").split()))
                    if node
                    else 0
                ),
            }
        )
    return rows


def _ensure_choice(
    session: Session,
    node: Node,
    *,
    key: str,
    text: str,
    next_node_id: str | None,
    cost_note: str,
    irreversible: bool,
) -> int:
    existing = session.exec(select(Choice).where(Choice.node_id == node.id)).all()

    for choice in existing:
        effect = session.get(ChoiceEffect, choice.id)
        if effect and (effect.effects_json or {}).get("key") == key:
            changed = False
            if next_node_id and choice.next_node_id != next_node_id:
                choice.next_node_id = next_node_id
                session.add(choice)
                changed = True
            if cost_note and effect.cost_note != cost_note:
                effect.cost_note = cost_note
                session.add(effect)
                changed = True
            return 0

    sort_order = max((c.sort_order for c in existing), default=0) + 1
    choice = Choice(
        node_id=node.id,
        text=text,
        next_node_id=next_node_id,
        preconditions_json={},
        sort_order=sort_order,
    )
    session.add(choice)
    session.flush()
    session.add(
        ChoiceEffect(
            choice_id=choice.id,
            cost_note=cost_note,
            effects_json={"key": key},
            irreversible=irreversible,
        )
    )
    return 1


async def _extract_chapter(
    session: Session, story: Story, chapter: Chapter, text: str, node_id: str
) -> tuple[int, int, int]:
    """章后抽取事实/伏笔；失败返回 0，不阻塞主链路。"""
    existing = [
        f.content
        for f in session.exec(
            select(WorldFact)
            .where(WorldFact.story_id == story.id)
            .order_by(WorldFact.created_at.desc())
            .limit(30)
        ).all()
    ]
    open_keys = [
        f.key for f in facts_store.open_foreshadows(session, story.id, limit=30)
    ]
    result = await extractor.run(
        {
            "chapter_title": chapter.title,
            "chapter_text": text,
            "existing_facts": existing,
            "open_keys": open_keys,
        }
    )
    if result.status != "ok":
        return (0, 0, 0)

    created_facts = facts_store.save_facts(
        session, story.id, result.output.get("facts", []), chapter_number=chapter.number
    )
    created_fs = facts_store.save_foreshadows(
        session, story.id, chapter.number, result.output.get("foreshadows", [])
    )
    paid = facts_store.mark_paid(
        session, story.id, result.output.get("paid_keys", [])
    )
    states_store.save_state(
        session, story.id, chapter.number, result.output.get("state") or {}
    )

    session.add(
        AgentRun(
            story_id=story.id,
            node_id=node_id,
            agent_name="extractor",
            output_json=result.output,
            status="ok",
            latency_ms=result.latency_ms,
            prompt_version=settings.prompt_version,
            model=settings.model_version,
        )
    )
    session.commit()

    if created_facts:
        try:
            rag.ensure_index(session, story.id, force=True)
        except Exception:
            logger.warning("事实索引重建失败", exc_info=True)

    return (created_facts, created_fs, paid)


async def extract_story(
    session: Session, story_id: str, *, force: bool = False
) -> dict:
    """给已写章节补抽取（跳过已抽过的，除非 force）。"""
    story = session.get(Story, story_id)
    if story is None:
        raise LongformError("作品不存在")

    chapters = [
        c
        for c in session.exec(
            select(Chapter)
            .where(Chapter.story_id == story_id)
            .order_by(Chapter.number)
        ).all()
        if c.node_id
    ]

    totals = {"chapters": 0, "facts": 0, "foreshadows": 0, "paid": 0}
    for chapter in chapters:
        node = session.get(Node, chapter.node_id)
        if node is None:
            continue
        if not force:
            done = session.exec(
                select(AgentRun).where(
                    AgentRun.node_id == node.id,
                    AgentRun.agent_name == "extractor",
                )
            ).first()
            if done is not None:
                continue

        created_facts, created_fs, paid = await _extract_chapter(
            session, story, chapter, node.prewritten_content, node.id
        )
        totals["chapters"] += 1
        totals["facts"] += created_facts
        totals["foreshadows"] += created_fs
        totals["paid"] += paid

    return totals


def wire_choices(session: Session, story_id: str) -> int:
    """把已写章节串起来。

    普通章：一个「继续」指向下一章；
    最后一个共享章：每个结局一个带代价的选择，指向对应结局章。
    幂等：已有同 key 的选择只补 next_node_id。
    """
    chapters = session.exec(
        select(Chapter).where(Chapter.story_id == story_id).order_by(Chapter.number)
    ).all()
    written = [c for c in chapters if c.node_id]
    if not written:
        return 0

    endings = session.exec(
        select(Ending).where(Ending.story_id == story_id).order_by(Ending.created_at)
    ).all()
    # 每个结局可能有多章：按章号串成链，最后一个共享章指向链头
    ending_groups: dict[str, list[Chapter]] = {}
    for chapter in written:
        if chapter.ending_key:
            ending_groups.setdefault(chapter.ending_key, []).append(chapter)
    for group in ending_groups.values():
        group.sort(key=lambda c: c.number)

    # 「最后一个共享章」按大纲判定：写第 1 章时就该知道它不是终点
    shared_numbers = [c.number for c in chapters if not c.ending_key]
    last_shared_number = max(shared_numbers) if shared_numbers else None

    by_number = {c.number: c for c in written}
    numbers = sorted(by_number)

    created = 0
    for chapter in written:
        node = session.get(Node, chapter.node_id)
        if node is None:
            continue

        if chapter.ending_key:
            group = ending_groups.get(chapter.ending_key, [])
            index = next(
                (i for i, c in enumerate(group) if c.number == chapter.number),
                len(group) - 1,
            )
            if index + 1 < len(group):
                nxt = group[index + 1]
                created += _ensure_choice(
                    session,
                    node,
                    key="ending-next",
                    text="继续",
                    next_node_id=nxt.node_id,
                    cost_note="",
                    irreversible=False,
                )
            continue

        if chapter.number == last_shared_number:
            for ending in endings:
                group = ending_groups.get(ending.key) or []
                target = group[0] if group else None
                created += _ensure_choice(
                    session,
                    node,
                    key=f"ending:{ending.key}",
                    text=f"走向「{ending.title}」",
                    next_node_id=target.node_id if target else None,
                    cost_note=(f"代价：{ending.loses}" if ending.loses else ""),
                    irreversible=True,
                )
        else:
            nxt = next((by_number[n] for n in numbers if n > chapter.number), None)
            if nxt is None:
                continue
            created += _ensure_choice(
                session,
                node,
                key="continue",
                text="继续",
                next_node_id=nxt.node_id,
                cost_note="",
                irreversible=False,
            )

    session.commit()
    return created
