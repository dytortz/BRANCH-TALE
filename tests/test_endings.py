import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.config import settings
from app.db import get_session
from app.main import app
from app.models import Chapter, Node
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


BRIEF = {
    "title": "灰塔·长篇",
    "premise": "守塔人忘掉了自己的名字。",
    "theme": "记得一个人与让灯亮着，只能选一个。",
    "tone": "冷、克制。",
    "taboos": "不写大团圆。",
    "endings": [
        {"key": "ashes", "title": "灰烬", "loses": "名字", "keeps": "孩子", "epitaph": "塔灭了。"},
        {"key": "name", "title": "陆昭", "loses": "身份", "keeps": "名字", "epitaph": "海在叫他。"},
        {"key": "keeper", "title": "守塔人", "loses": "记忆", "keeps": "塔火", "epitaph": "台阶不变。"},
    ],
}


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(settings, "author_password", "")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    def override():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = override
    client = TestClient(app, client=("127.0.0.1", 50000))
    with Session(engine) as session:
        yield client, session
    app.dependency_overrides.clear()


def _fake(monkeypatch):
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
                    "summary": "本章摘要",
                    "issues": [],
                    "conflicts": [],
                },
                ensure_ascii=False,
            )
        return CLEAN_TEXT

    monkeypatch.setattr(llm, "generate_text", fake_generate)


def _make_story(session, title="灰塔·长篇", chapters=4):
    return longform.save_plan(
        session,
        dict(BRIEF, title=title),
        {
            "chapters": [
                {"number": 1, "title": "第一章", "goal": "留住灯", "ending_key": ""},
                {"number": 2, "title": "灰烬", "goal": "收束", "ending_key": "ashes"},
                {"number": 3, "title": "陆昭", "goal": "收束", "ending_key": "name"},
                {"number": 4, "title": "守塔人", "goal": "收束", "ending_key": "keeper"},
            ][:chapters],
            "chapter_count": chapters,
        },
    )


def _write_and_publish(session, story, count):
    for number in range(1, count + 1):
        asyncio.run(longform.write_chapter(session, story.id, number))
    nodes = session.exec(select(Node).where(Node.story_id == story.id)).all()
    for node in nodes:
        node.status = "published"
        session.add(node)
    session.commit()
    return {
        c.number: c
        for c in session.exec(
            select(Chapter).where(Chapter.story_id == story.id)
        ).all()
    }


def test_reader_shows_ending_card(env, monkeypatch):
    client, session = env
    _fake(monkeypatch)
    story = _make_story(session)
    chapters = _write_and_publish(session, story, 4)

    resp = client.get(f"/read/{chapters[2].node_id}")
    assert resp.status_code == 200
    assert "灰烬" in resp.text
    assert "塔灭了。" in resp.text
    assert "所有结局" in resp.text


def test_endings_list_and_choice_cost(env, monkeypatch):
    client, session = env
    _fake(monkeypatch)
    story = _make_story(session)
    chapters = _write_and_publish(session, story, 4)

    page = client.get("/endings")
    assert page.status_code == 200
    assert "灰塔·长篇" in page.text
    for title in ("灰烬", "陆昭", "守塔人"):
        assert title in page.text

    shared = client.get(f"/read/{chapters[1].node_id}")
    assert shared.status_code == 200
    assert "代价：" in shared.text
    assert "走向「灰烬」" in shared.text


def test_author_chapters_page(env, monkeypatch):
    client, session = env
    _fake(monkeypatch)
    story = _make_story(session)
    chapters = {
        c.number: c
        for c in session.exec(
            select(Chapter).where(Chapter.story_id == story.id)
        ).all()
    }

    page = client.get(f"/author/stories/{story.id}/chapters")
    assert page.status_code == 200
    assert "第一章" in page.text
    assert "生成本章" in page.text

    resp = client.post(
        f"/author/chapters/{chapters[1].id}/write", follow_redirects=False
    )
    assert resp.status_code == 303
    assert "written=1" in resp.headers["location"]

    done = client.get(f"/author/stories/{story.id}/chapters")
    assert "已写" in done.text
