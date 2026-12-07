import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.agents import critic, writer
from app.models import Chapter
from app.services import llm, longform


@pytest.fixture()
def env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        story = longform.save_plan(
            session,
            {
                "title": "灰塔·长篇",
                "premise": "守塔人忘掉了自己的名字。",
                "theme": "记得一个人与让灯亮着，只能选一个。",
                "tone": "冷、克制。",
                "taboos": "不写大团圆。",
                "endings": [
                    {"key": "ashes", "title": "灰烬", "epitaph": "塔灭了。"},
                    {"key": "name", "title": "陆昭", "epitaph": "海在叫他。"},
                    {"key": "keeper", "title": "守塔人", "epitaph": "台阶不变。"},
                ],
            },
            {
                "chapters": [
                    {"number": 1, "title": "第一章", "goal": "他要留住灯", "ending_key": ""},
                    {"number": 2, "title": "第二章", "goal": "他要留住名字", "ending_key": ""},
                    {"number": 3, "title": "第三章", "goal": "落点", "ending_key": "ashes"},
                ],
                "chapter_count": 3,
            },
        )
        yield session, story


DEFAULT_TEXT = "雪落在铁门上。他数到一百一十三级，停住了。" * 20


def _fake(
    monkeypatch,
    *,
    text=DEFAULT_TEXT,
    scores=None,
    conflicts=None,
):
    async def fake_generate(messages, **kwargs):
        system = messages[0]["content"]
        if "共情审校" in system:
            return json.dumps(
                {
                    "scores": scores
                    or {"concrete": 4, "cost": 4, "irreversible": 4, "restraint": 4},
                    "summary": "他数台阶，停住。",
                    "issues": [],
                    "conflicts": conflicts or [],
                },
                ensure_ascii=False,
            )
        return text

    monkeypatch.setattr(llm, "generate_text", fake_generate)


def test_writer_prompt_has_bible(monkeypatch):
    captured = {}

    async def fake_generate(messages, **kwargs):
        captured["messages"] = messages
        return "雪落在铁门上。" * 40

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        writer.run(
            {
                "theme": "记得一个人与让灯亮着，只能选一个。",
                "tone": "冷",
                "taboos": "不写大团圆",
                "style_anchor": "他记得灰。",
                "chapter_number": 1,
                "chapter_title": "第一章",
                "chapter_goal": "留住灯",
                "previous_summary": "",
                "facts": ["塔火只认无名者。"],
                "characters": {},
            },
            target_words=4000,
        )
    )
    assert result.status == "ok"
    assert result.output["chars"] > 200
    user = captured["messages"][1]["content"]
    assert "记得一个人与让灯亮着" in user
    assert "4000" in user


def test_critic_low_scores_become_conflicts(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return json.dumps(
            {
                "scores": {"concrete": 1, "cost": 3, "irreversible": 3, "restraint": 3},
                "summary": "摘要",
                "issues": [],
                "conflicts": [],
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(critic.run({"theme": "t"}, "正文" * 200))
    severities = {c["severity"] for c in result.output["conflicts"]}
    assert "high" in severities
    assert result.output["summary"] == "摘要"


def test_write_chapter_creates_node_and_summary(env, monkeypatch):
    session, story = env
    _fake(monkeypatch)
    result = asyncio.run(longform.write_chapter(session, story.id, 1))

    assert result.node is not None
    assert result.gate == "release"
    chapter = session.exec(select(Chapter).where(Chapter.number == 1)).first()
    assert chapter.status == "written"
    assert chapter.node_id == result.node.id
    assert chapter.summary == "他数台阶，停住。"


def test_low_score_leads_to_needs_review(env, monkeypatch):
    session, story = env
    _fake(monkeypatch, scores={"concrete": 2, "cost": 2, "irreversible": 2, "restraint": 2})
    result = asyncio.run(longform.write_chapter(session, story.id, 1))
    assert result.gate == "review"
    assert result.node.status == "needs_review"


def test_high_conflict_degrades_without_node(env, monkeypatch):
    session, story = env
    _fake(
        monkeypatch,
        conflicts=[
            {
                "severity": "high",
                "type": "rule",
                "message": "与塔火规则矛盾",
                "evidence": {},
                "dedup_key": "fire",
            }
        ],
    )
    result = asyncio.run(longform.write_chapter(session, story.id, 1))
    assert result.degraded is True
    assert result.node is None
    chapter = session.exec(select(Chapter).where(Chapter.number == 1)).first()
    assert chapter.node_id is None


def test_write_twice_raises(env, monkeypatch):
    session, story = env
    _fake(monkeypatch)
    asyncio.run(longform.write_chapter(session, story.id, 1))
    with pytest.raises(longform.LongformError):
        asyncio.run(longform.write_chapter(session, story.id, 1))


def test_writer_retries_when_too_short(monkeypatch):
    calls = []

    async def fake_generate(messages, **kwargs):
        calls.append(messages)
        if len(calls) == 1:
            return "短。"
        return "雪落在铁门上。" * 60

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        writer.run(
            {
                "theme": "t",
                "tone": "",
                "taboos": "",
                "style_anchor": "",
                "chapter_number": 1,
                "chapter_title": "一",
                "chapter_goal": "g",
                "previous_summary": "",
                "facts": [],
                "characters": {},
            },
            target_words=1000,
        )
    )
    assert result.status == "ok"
    assert result.output["chars"] > 200
    assert len(calls) == 2
