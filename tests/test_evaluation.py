import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.agents import judge
from app.models import Node
from app.services import evaluation, llm, longform

BRIEF = {
    "title": "评测样书",
    "premise": "守塔人忘掉了自己的名字。",
    "theme": "记得一个人与让灯亮着，只能选一个。",
    "tone": "冷、克制。",
    "taboos": "不写大团圆。",
    "endings": [
        {"key": "ashes", "title": "灰烬", "epitaph": "塔灭了。"},
        {"key": "name", "title": "陆昭", "epitaph": "海在叫他。"},
        {"key": "keeper", "title": "守塔人", "epitaph": "台阶不变。"},
    ],
}


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def _fake(monkeypatch):
    async def fake_generate(messages, **kwargs):
        system = messages[0]["content"]
        if "连续性审校" in system:
            return json.dumps({"verdict": "ok", "issues": []}, ensure_ascii=False)
        if "共情审校" in system:
            return json.dumps(
                {
                    "scores": {
                        "concrete": 4,
                        "cost": 4,
                        "irreversible": 4,
                        "restraint": 4,
                    },
                    "summary": "本章摘要",
                    "issues": [],
                    "conflicts": [],
                },
                ensure_ascii=False,
            )
        return "雪落在铁门上。他数到一百一十三级，停住了。" * 20

    monkeypatch.setattr(llm, "generate_text", fake_generate)


def _story_with_endings(session, monkeypatch):
    _fake(monkeypatch)
    story = longform.save_plan(
        session,
        BRIEF,
        {
            "chapters": [
                {"number": 1, "title": "第一章", "goal": "留住灯", "ending_key": ""},
                {"number": 2, "title": "灰烬", "goal": "收束", "ending_key": "ashes"},
                {"number": 3, "title": "陆昭", "goal": "收束", "ending_key": "name"},
                {"number": 4, "title": "守塔人", "goal": "收束", "ending_key": "keeper"},
            ],
            "chapter_count": 4,
        },
    )
    for number in range(1, 5):
        asyncio.run(longform.write_chapter(session, story.id, number))

    nodes = session.exec(select(Node).where(Node.story_id == story.id)).all()
    for node in nodes:
        node.status = "published"
        session.add(node)
    session.commit()
    return story


def test_repetition_rate_flags_duplicate_text():
    same = ["雪落在铁门上，他数到一百一十三级。"] * 2
    distinct = ["雪落在铁门上，他数到一百一十三级。", "海面上升起一层薄雾，灯塔没有亮。"]

    assert evaluation.repetition_rate(same) > 0.8
    assert evaluation.repetition_rate(distinct) < 0.2


def test_repeated_sentences_detected():
    texts = [
        "他记得灰，塔是灰的，海也是灰的。",
        "他记得灰，塔是灰的，海也是灰的。",
    ]
    assert evaluation.repeated_sentences(texts)


def test_endings_reachable_and_blocked(session, monkeypatch):
    story = _story_with_endings(session, monkeypatch)

    data = asyncio.run(evaluation.evaluate_story(session, story.id))
    assert data["endings_reachable"] == {
        "ashes": True,
        "name": True,
        "keeper": True,
    }

    blocked = session.exec(
        select(Node).where(Node.story_id == story.id, Node.chapter == 2)
    ).first()
    blocked.status = "draft"
    session.add(blocked)
    session.commit()

    data2 = asyncio.run(evaluation.evaluate_story(session, story.id))
    assert data2["endings_reachable"]["ashes"] is False


def test_empathy_aggregated_and_report_rendered(session, monkeypatch):
    story = _story_with_endings(session, monkeypatch)
    data = asyncio.run(evaluation.evaluate_story(session, story.id))

    assert data["chapters"] == 4
    assert data["empathy"]["concrete"] == 4.0

    report = evaluation.render_report(data)
    assert "## 重复" in report
    assert "可达" in report


def test_judge_parses_json(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return json.dumps({"verdict": "warn", "issues": []}, ensure_ascii=False)

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        judge.run(
            {"theme": "", "previous_summary": "", "chapter_text": "正文", "facts": []},
            "第一章",
        )
    )
    assert result.status == "ok"
    assert result.output["verdict"] == "warn"
