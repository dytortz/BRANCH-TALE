"""D10.5：长篇流水线服务层：把「作者简报 + 规划结果」落库。"""
from __future__ import annotations

from sqlmodel import Session, select

from app.agents import planner
from app.models import Chapter, Ending, Story, StoryBible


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
