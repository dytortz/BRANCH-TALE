"""D10.5：长篇流水线服务层。

- plan 部分：作者简报 + 规划结果落库（D10.5a）
- write 部分：章级写作 + 共情审校 + Gate + 建 Node + 回填章节（D10.5b）
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session, select

from app.agents import critic, merge, planner, writer
from app.config import settings
from app.models import AgentRun, Chapter, Conflict, Ending, Node, Story, StoryBible
from app.services import rag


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

    for chapter in plan["chapters"]:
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
    }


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

    _store_conflicts(session, conflicts, runs)
    session.commit()

    return WriteResult(node, decision, scores, conflicts, len(runs), False)
