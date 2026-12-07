import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.agents import planner
from app.models import Chapter, Ending, Story, StoryBible
from app.services import llm, longform

BRIEF = {
    "title": "灰塔·长篇",
    "premise": "守塔人忘掉了自己的名字。",
    "theme": "记得一个人，和让一盏灯继续亮着，只能选一个。",
    "tone": "冷、慢、克制。",
    "taboos": "不写大团圆。",
    "endings": [
        {"key": "ashes", "title": "灰烬", "loses": "名字", "keeps": "孩子", "epitaph": "塔灭了。"},
        {"key": "name", "title": "陆昭", "loses": "身份", "keeps": "名字", "epitaph": "海在叫他。"},
        {"key": "keeper", "title": "守塔人", "loses": "记忆", "keeps": "塔火", "epitaph": "台阶不变。"},
    ],
}


def test_plan_prompt_contains_theme_and_endings(monkeypatch):
    captured = {}

    async def fake_generate(messages):
        captured["messages"] = messages
        return json.dumps(
            {
                "volumes": [
                    {
                        "title": "卷",
                        "chapters": [
                            {"number": 1, "title": "甲", "goal": "g", "ending_key": ""},
                            {"number": 2, "title": "乙", "goal": "g", "ending_key": "ashes"},
                            {"number": 3, "title": "丙", "goal": "g", "ending_key": "name"},
                            {"number": 4, "title": "丁", "goal": "g", "ending_key": "keeper"},
                        ],
                    }
                ]
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    raw = asyncio.run(planner.plan(BRIEF, chapter_count=4))
    assert len(raw["chapters"]) == 4

    user = captured["messages"][1]["content"]
    assert BRIEF["theme"] in user
    assert 'key="ashes"' in user


def test_plan_renumbers_and_requires_all_endings(monkeypatch):
    async def missing_endings(messages):
        return json.dumps(
            {
                "volumes": [
                    {
                        "title": "卷",
                        "chapters": [
                            {"number": 9, "title": "甲", "ending_key": "ashes"},
                            {"number": 10, "title": "乙"},
                        ],
                    }
                ]
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(llm, "generate_text", missing_endings)
    with pytest.raises(planner.PlannerError):
        asyncio.run(planner.plan(BRIEF, chapter_count=2))

    async def full(messages):
        return json.dumps(
            {
                "volumes": [
                    {
                        "title": "卷",
                        "chapters": [
                            {"number": 9, "title": "甲", "ending_key": ""},
                            {"number": 10, "title": "乙", "ending_key": "ashes"},
                            {"number": 11, "title": "丙", "ending_key": "name"},
                            {"number": 12, "title": "丁", "ending_key": "keeper"},
                        ],
                    }
                ]
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(llm, "generate_text", full)
    plan = asyncio.run(planner.plan(BRIEF, chapter_count=4))
    assert [c["number"] for c in plan["chapters"]] == [1, 2, 3, 4]


def test_save_plan_persists_everything():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        story = longform.save_plan(
            session,
            BRIEF,
            {
                "chapters": [
                    {"number": 1, "title": "一", "goal": "g", "ending_key": ""},
                    {"number": 2, "title": "二", "goal": "g", "ending_key": "ashes"},
                ],
                "chapter_count": 2,
            },
        )
        assert session.get(StoryBible, story.id).theme == BRIEF["theme"]
        assert len(session.exec(select(Ending)).all()) == 3
        assert [c.number for c in session.exec(select(Chapter)).all()] == [1, 2]
        assert session.get(Story, story.id).title == BRIEF["title"]


def test_save_plan_rejects_duplicate_title():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    plan = {"chapters": [{"number": 1, "title": "一", "goal": "", "ending_key": ""}], "chapter_count": 1}
    with Session(engine) as session:
        longform.save_plan(session, BRIEF, plan)
        with pytest.raises(longform.LongformError):
            longform.save_plan(session, BRIEF, plan)