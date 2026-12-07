import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings
from app.db import get_session
from app.main import app
from app.seed import seed_demo
from app.services import cache, generator, llm, rag


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "stream_delay_ms", 0)  # 测试不睡
    monkeypatch.setattr(settings, "llm_api_key", "")     # 默认不联网
    cache.clear()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        seed_demo(s)

    def override():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        cache.clear()


def _events(resp):
    out = []
    for frame in resp.text.split("\n\n"):
        if not frame.strip():
            continue
        event, data = None, None
        for line in frame.splitlines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        out.append((event, data))
    return out


def test_stream_contract(client):
    with client.stream("GET", "/api/choose/graytower-c1") as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"
        resp.read()

    events = _events(resp)
    names = [e for e, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert "state_update" in names

    tokens = [d for e, d in events if e == "token"]
    assert "".join(t["t"] for t in tokens).strip()
    assert events[-1][1]["next_node_id"] == "graytower-n2"


def test_dangling_choice_has_no_next_node(client):
    with client.stream("GET", "/api/choose/graytower-c3") as resp:
        assert resp.status_code == 200
        resp.read()

    events = _events(resp)
    assert events[-1][0] == "done"
    assert events[-1][1]["next_node_id"] is None
    assert any(e == "token" for e, _ in events)


def test_unknown_choice_returns_404(client):
    resp = client.get("/api/choose/nope")
    assert resp.status_code == 404


def test_generated_text_is_cached(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    calls = []

    async def fake_generate(messages, **kwargs):
        calls.append(messages)
        return "他推开门，雪落进来。"

    monkeypatch.setattr(llm, "generate_text", fake_generate)

    with client.stream("GET", "/api/choose/graytower-c3") as resp:
        resp.read()
    first = _events(resp)
    assert first[0][0] == "meta"
    assert first[0][1]["cached"] is False
    assert "".join(d["t"] for e, d in first if e == "token") == "他推开门，雪落进来。"
    assert first[-1][1]["next_node_id"] is None
    assert len(calls) == 1

    with client.stream("GET", "/api/choose/graytower-c3") as resp:
        resp.read()
    second = _events(resp)
    assert second[0][1]["cached"] is True
    assert "".join(d["t"] for e, d in second if e == "token") == "他推开门，雪落进来。"
    assert len(calls) == 1  # 第二次没有打模型


def test_without_api_key_falls_back_to_placeholder(client):
    with client.stream("GET", "/api/choose/graytower-c3") as resp:
        resp.read()

    events = _events(resp)
    names = [e for e, _ in events]
    assert names[0] == "meta"
    assert "degraded" in names
    text = "".join(d["t"] for e, d in events if e == "token")
    assert text == generator.PENDING_TEXT


def test_llm_failure_degrades_and_is_not_cached(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    calls = []

    async def boom(messages, **kwargs):
        calls.append(1)
        raise llm.LLMError("boom")

    monkeypatch.setattr(llm, "generate_text", boom)

    for _ in range(2):
        with client.stream("GET", "/api/choose/graytower-c3") as resp:
            resp.read()
        events = _events(resp)
        assert any(e == "degraded" for e, _ in events)
        assert "".join(d["t"] for e, d in events if e == "token") == generator.PENDING_TEXT

    assert len(calls) == 2  # 降级结果不进缓存


def test_published_choice_writes_snapshot(client):
    with client.stream("GET", "/api/choose/graytower-c1") as resp:
        resp.read()

    events = _events(resp)
    state = next(d for e, d in events if e == "state_update")
    assert state["characters"]["守塔人"]["memory"] == "松动"
    assert state["deltas"] == [
        {"character": "守塔人", "field": "memory", "from": "残缺", "to": "松动"}
    ]

    done = events[-1][1]
    assert done["next_node_id"] == "graytower-n2"
    assert done["snapshot_id"]


def test_second_choice_chains_on_same_branch(client):
    with client.stream("GET", "/api/choose/graytower-c1") as resp:
        resp.read()
    first_snapshot = _events(resp)[-1][1]["snapshot_id"]

    with client.stream("GET", "/api/choose/graytower-c5") as resp:
        resp.read()
    events = _events(resp)

    state = next(d for e, d in events if e == "state_update")
    assert state["characters"]["守塔人"]["memory"] == "清晰"  # 接着上一分支的 松动 走
    assert state["deltas"][0]["from"] == "松动"

    done = events[-1][1]
    assert done["snapshot_id"] and done["snapshot_id"] != first_snapshot


def test_generated_choice_writes_no_snapshot(client):
    with client.stream("GET", "/api/choose/graytower-c3") as resp:
        resp.read()

    events = _events(resp)
    state = next(d for e, d in events if e == "state_update")
    assert state["deltas"] == []
    assert state["characters"]["守塔人"]["memory"] == "残缺"

    done = events[-1][1]
    assert done["snapshot_id"] is None
    assert done["next_node_id"] is None


def test_generation_uses_retrieved_facts(client, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    calls = []

    async def fake_generate(messages, **kwargs):
        calls.append(messages)
        return "他开口。"

    hit = rag.FactHit(
        id="graytower-f5",
        content="塔火只能由无名者点燃。",
        fact_type="rule",
        subject="塔火",
        score=0.9,
    )
    monkeypatch.setattr(llm, "generate_text", fake_generate)
    monkeypatch.setattr(rag, "retrieve", lambda *a, **k: [hit])

    with client.stream("GET", "/api/choose/graytower-c3") as resp:
        resp.read()

    assert calls, "LLM 没有被调用"
    prompt_text = calls[0][1]["content"]
    assert "塔火只能由无名者点燃。" in prompt_text