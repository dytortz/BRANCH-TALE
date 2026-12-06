import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings
from app.db import get_session
from app.main import app
from app.seed import seed_demo


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "stream_delay_ms", 0)  # 测试不睡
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