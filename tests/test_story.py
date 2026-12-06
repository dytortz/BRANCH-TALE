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
    monkeypatch.setattr(settings, "author_password", "")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        seed_demo(s)

    def override_session():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        yield TestClient(app, client=("127.0.0.1", 50000))
    finally:
        app.dependency_overrides.clear()


def test_create_story(client):
    resp = client.post(
        "/author/stories/new",
        data={"title": "第二部作品", "premise": "一座会忘记人的城。"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    page = client.get("/author")
    assert "第二部作品" in page.text
    assert "一座会忘记人的城。" in page.text


def test_edit_story(client):
    resp = client.post(
        "/author/stories/graytower/edit",
        data={"title": "灰塔（修订）", "premise": "守塔人丢失了自己的名字。"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "已保存" in resp.text
    assert "灰塔（修订）" in resp.text