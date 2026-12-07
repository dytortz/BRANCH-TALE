import asyncio
import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.services import llm, longform, metering

CLEAN = (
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

BRIEF = {
    "title": "计量样书",
    "premise": "守塔人忘掉了自己的名字。",
    "theme": "记得一个人与让灯亮着，只能选一个。",
    "tone": "冷、克制。",
    "taboos": "不写大团圆。",
    "endings": [{"key": "ashes", "title": "灰烬", "epitaph": "塔灭了。"}],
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


def test_estimate_cost():
    assert metering.estimate_cost(3000, 3000) > 0
    assert metering.estimate_cost(0, 0) == 0


def test_story_stats(session, monkeypatch):
    async def fake_generate(messages, **kwargs):
        if "共情审校" in messages[0]["content"]:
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
        return CLEAN

    monkeypatch.setattr(llm, "generate_text", fake_generate)

    story = longform.save_plan(
        session,
        BRIEF,
        {
            "chapters": [
                {"number": 1, "title": "第一章", "goal": "g", "ending_key": ""},
                {"number": 2, "title": "灰烬", "goal": "收束", "ending_key": "ashes"},
            ],
            "chapter_count": 2,
        },
    )
    asyncio.run(longform.write_chapter(session, story.id, 1))

    stats = metering.story_stats(session, story.id)
    assert stats["chapters_planned"] == 2
    assert stats["chapters_written"] == 1
    assert stats["chars"] > 200
    assert stats["agent_runs"] == 2
    assert stats["estimated_cost_rmb"] > 0
