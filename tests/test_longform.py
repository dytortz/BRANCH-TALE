import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.agents import critic, writer
from app.models import AgentRun, Chapter, Choice, ChoiceEffect, Foreshadow, Node, WorldFact
from app.services import llm, longform

CLEAN_TEXT = (
    "雪落在铁门上，他把灯举高了一点，灯芯是干的。"
    "石阶结了一层薄冰，他数到一百一十三级，停住了。"
    "海在下面响，像有人在很远的地方推一扇门。"
    "他伸手去摸口袋里的火石，指尖碰到一枚铜钥匙。"
    "钥匙上的字被磨平了，摸着却还像一个人的名字。"
    "他张了张嘴，什么声音也没有出来。"
    "风从门缝里挤进去，屋里的火苗歪了一下。"
    "他低下头，把灯放在最下面一级台阶上，坐着没动。"
    "雪很快落满了灯罩，光从雪底下透出来，很暗。"
    "远处传来一声汽笛，像是船在雾里找岸。"
    "他想起七年前的那个冬夜，塔火也是这样亮着。"
    "他站起来，拍了拍膝盖上的雪，往塔上走。"
)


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


DEFAULT_TEXT = CLEAN_TEXT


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
        return CLEAN_TEXT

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
        return CLEAN_TEXT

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


LOOP_TEXT = "他说，你藏着的呢。退了热就不烧。" * 20


def _writer_context():
    return {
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
    }


def test_writer_rewrites_looping_text(monkeypatch):
    calls = []

    async def fake_generate(messages, **kwargs):
        calls.append(messages)
        return LOOP_TEXT if len(calls) == 1 else CLEAN_TEXT

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(writer.run(_writer_context(), target_words=300))

    assert result.status == "ok"
    assert len(calls) == 2
    assert result.output["loop"]["max_sentence_repeat"] <= 3


def test_writer_fails_on_persistent_loop(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return LOOP_TEXT

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(writer.run(_writer_context(), target_words=300))

    assert result.status == "failed"
    assert "循环" in (result.error or "")


def test_write_chapter_extracts_facts(env, monkeypatch):
    session, story = env

    async def fake_generate(messages, **kwargs):
        system = messages[0]["content"]
        if "抽取器" in system:
            return json.dumps(
                {
                    "facts": [
                        {
                            "fact_type": "place",
                            "subject": "塔",
                            "content": "塔基有一百一十三级石阶。",
                        }
                    ],
                    "foreshadows": [
                        {
                            "key": "key-name",
                            "note": "铜钥匙上的刻字",
                            "planned_payoff": "结局",
                        }
                    ],
                    "paid_keys": [],
                },
                ensure_ascii=False,
            )
        if "共情审校" in system:
            return json.dumps(
                {
                    "scores": {
                        "concrete": 4,
                        "cost": 4,
                        "irreversible": 4,
                        "restraint": 4,
                    },
                    "summary": "摘要",
                    "issues": [],
                    "conflicts": [],
                },
                ensure_ascii=False,
            )
        return CLEAN_TEXT

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    asyncio.run(longform.write_chapter(session, story.id, 1))

    assert session.exec(
        select(WorldFact).where(WorldFact.story_id == story.id)
    ).all()
    assert session.exec(
        select(Foreshadow).where(Foreshadow.story_id == story.id)
    ).all()
    runs = session.exec(
        select(AgentRun).where(AgentRun.agent_name == "extractor")
    ).all()
    assert len(runs) == 1


def test_writer_prompt_includes_state_and_banned():
    messages = writer.build_messages(
        {
            "theme": "t",
            "tone": "",
            "taboos": "",
            "style_anchor": "",
            "chapter_number": 3,
            "chapter_title": "三",
            "chapter_goal": "g",
            "previous_summary": "",
            "facts": [],
            "characters": {},
            "previous_state": "时间：夜；物件：灯油=半罐",
            "banned_sentences": ["他站起来，膝盖响了一声"],
        },
        1000,
    )
    user = messages[1]["content"]
    assert "时间：夜" in user
    assert "膝盖响了一声" in user


def test_writer_rewrites_reused_sentences(monkeypatch):
    banned = "他站起来，膝盖响了一声"
    calls = []

    async def fake_generate(messages, **kwargs):
        calls.append(messages)
        if len(calls) == 1:
            return banned + "。" + CLEAN_TEXT
        return CLEAN_TEXT

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    context = _writer_context()
    context["banned_sentences"] = [banned]

    result = asyncio.run(writer.run(context, target_words=300))

    assert result.status == "ok"
    assert len(calls) == 2
    assert banned not in result.output["text"]


def test_save_plan_puts_endings_last(env):
    session, _story = env
    story = longform.save_plan(
        session,
        {
            "title": "长篇四",
            "premise": "x",
            "theme": "t",
            "tone": "",
            "taboos": "",
            "endings": [
                {"key": "ashes", "title": "灰烬"},
                {"key": "keeper", "title": "守塔人"},
            ],
        },
        {
            "chapters": [
                {"number": 1, "title": "甲", "goal": "g", "ending_key": ""},
                {"number": 2, "title": "乙", "goal": "g", "ending_key": "ashes"},
                {"number": 3, "title": "丙", "goal": "g", "ending_key": ""},
                {"number": 4, "title": "丁", "goal": "g", "ending_key": "keeper"},
            ],
            "chapter_count": 4,
        },
    )
    chapters = session.exec(
        select(Chapter).where(Chapter.story_id == story.id).order_by(Chapter.number)
    ).all()
    assert [c.title for c in chapters] == ["甲", "丙", "乙", "丁"]
    assert [c.ending_key for c in chapters] == ["", "", "ashes", "keeper"]


def _make_five(session):
    return longform.save_plan(
        session,
        {
            "title": "长篇二",
            "premise": "x",
            "theme": "t",
            "tone": "",
            "taboos": "",
            "endings": [
                {"key": "ashes", "title": "灰烬", "loses": "名字"},
                {"key": "name", "title": "陆昭", "loses": "身份"},
                {"key": "keeper", "title": "守塔人", "loses": "记忆"},
            ],
        },
        {
            "chapters": [
                {"number": 1, "title": "一", "goal": "g", "ending_key": ""},
                {"number": 2, "title": "二", "goal": "g", "ending_key": ""},
                {"number": 3, "title": "三", "goal": "g", "ending_key": "ashes"},
                {"number": 4, "title": "四", "goal": "g", "ending_key": "name"},
                {"number": 5, "title": "五", "goal": "g", "ending_key": "keeper"},
            ],
            "chapter_count": 5,
        },
    )


def _make_six(session):
    return longform.save_plan(
        session,
        {
            "title": "长篇三",
            "premise": "x",
            "theme": "t",
            "tone": "",
            "taboos": "",
            "endings": [
                {"key": "ashes", "title": "灰烬", "loses": "名字"},
                {"key": "name", "title": "陆昭", "loses": "身份"},
                {"key": "keeper", "title": "守塔人", "loses": "记忆"},
            ],
        },
        {
            "chapters": [
                {"number": 1, "title": "一", "goal": "g", "ending_key": ""},
                {"number": 2, "title": "二", "goal": "g", "ending_key": ""},
                {"number": 3, "title": "三", "goal": "g", "ending_key": "ashes"},
                {"number": 4, "title": "四", "goal": "g", "ending_key": "ashes"},
                {"number": 5, "title": "五", "goal": "g", "ending_key": "name"},
                {"number": 6, "title": "六", "goal": "g", "ending_key": "keeper"},
            ],
            "chapter_count": 6,
        },
    )


def test_wire_choices_links_continue_and_endings(env, monkeypatch):
    session, _story = env
    _fake(monkeypatch)
    story = _make_five(session)

    for number in range(1, 6):
        asyncio.run(longform.write_chapter(session, story.id, number))

    chapters = {
        c.number: c
        for c in session.exec(
            select(Chapter).where(Chapter.story_id == story.id)
        ).all()
    }

    first = session.get(Node, chapters[1].node_id)
    second = session.get(Node, chapters[2].node_id)

    first_choices = session.exec(
        select(Choice).where(Choice.node_id == first.id)
    ).all()
    assert len(first_choices) == 1
    assert first_choices[0].text == "继续"
    assert first_choices[0].next_node_id == second.id

    second_choices = session.exec(
        select(Choice).where(Choice.node_id == second.id)
    ).all()
    assert len(second_choices) == 3
    assert {c.next_node_id for c in second_choices} == {
        chapters[3].node_id,
        chapters[4].node_id,
        chapters[5].node_id,
    }
    effects = [session.get(ChoiceEffect, c.id) for c in second_choices]
    assert all(e and e.cost_note.startswith("代价：") for e in effects)


def test_wire_choices_is_idempotent(env, monkeypatch):
    session, _story = env
    _fake(monkeypatch)
    story = _make_five(session)
    asyncio.run(longform.write_chapter(session, story.id, 1))

    before = len(session.exec(select(Choice)).all())
    assert longform.wire_choices(session, story.id) == 0
    assert len(session.exec(select(Choice)).all()) == before


def test_wire_chains_multi_chapter_endings(env, monkeypatch):
    session, _story = env
    _fake(monkeypatch)
    story = _make_six(session)

    for number in range(1, 7):
        asyncio.run(longform.write_chapter(session, story.id, number))

    chapters = {
        c.number: c
        for c in session.exec(
            select(Chapter).where(Chapter.story_id == story.id)
        ).all()
    }

    last_shared = session.get(Node, chapters[2].node_id)
    picks = session.exec(
        select(Choice).where(Choice.node_id == last_shared.id)
    ).all()
    assert {c.next_node_id for c in picks} == {
        chapters[3].node_id,
        chapters[5].node_id,
        chapters[6].node_id,
    }

    first_ending = session.get(Node, chapters[3].node_id)
    chain = session.exec(
        select(Choice).where(Choice.node_id == first_ending.id)
    ).all()
    assert len(chain) == 1
    assert chain[0].next_node_id == chapters[4].node_id
