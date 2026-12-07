import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.agents import extractor, writer
from app.models import Foreshadow, Story, WorldFact
from app.services import facts, llm


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(Story(id="s1", title="测试作品", premise=""))
        s.commit()
        yield s


def test_save_facts_dedupes(session):
    first = facts.save_facts(
        session, "s1", [{"fact_type": "place", "content": "塔基有一百一十三级石阶。"}]
    )
    second = facts.save_facts(
        session, "s1", [{"fact_type": "place", "content": "塔基有一百一十三级石阶。"}]
    )
    third = facts.save_facts(
        session, "s1", [{"fact_type": "item", "content": "铜钥匙上的刻字被磨平了。"}]
    )

    assert (first, second, third) == (1, 0, 1)
    assert len(session.exec(select(WorldFact)).all()) == 2


def test_foreshadow_lifecycle(session):
    made = facts.save_foreshadows(
        session,
        "s1",
        1,
        [{"key": "key-name", "note": "铜钥匙上的刻字", "planned_payoff": "结局"}],
    )
    again = facts.save_foreshadows(
        session, "s1", 2, [{"key": "key-name", "note": "重复"}]
    )
    assert (made, again) == (1, 0)

    open_rows = facts.open_foreshadows(session, "s1")
    assert len(open_rows) == 1

    assert facts.mark_paid(session, "s1", ["key-name"]) == 1
    row = session.exec(select(Foreshadow)).first()
    assert row.status == "paid"
    assert facts.open_foreshadows(session, "s1") == []


def test_extractor_parses_json(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return json.dumps(
            {
                "facts": [
                    {"fact_type": "rule", "subject": "塔火", "content": "塔火只认无名者。"}
                ],
                "foreshadows": [
                    {"key": "fire-name", "note": "说真名会熄火", "planned_payoff": ""}
                ],
                "paid_keys": ["old-key"],
                "state": {
                    "time": "夜",
                    "place": "塔顶",
                    "items": {"灯油": "半罐"},
                    "people": {"孩子": "塔下"},
                    "open_actions": ["他要去挑油"],
                },
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        extractor.run(
            {"chapter_title": "第一章", "chapter_text": "正文", "existing_facts": [], "open_keys": []}
        )
    )
    assert result.status == "ok"
    assert result.output["facts"][0]["fact_type"] == "rule"
    assert result.output["foreshadows"][0]["key"] == "fire-name"
    assert result.output["paid_keys"] == ["old-key"]
    assert result.output["state"]["time"] == "夜"


def test_writer_prompt_includes_foreshadows():
    messages = writer.build_messages(
        {
            "theme": "t",
            "tone": "",
            "taboos": "",
            "style_anchor": "",
            "chapter_number": 2,
            "chapter_title": "第二章",
            "chapter_goal": "g",
            "previous_summary": "",
            "facts": [],
            "characters": {},
            "open_foreshadows": ["铜钥匙上的刻字还没有回收"],
        },
        1000,
    )
    assert "铜钥匙上的刻字还没有回收" in messages[1]["content"]
