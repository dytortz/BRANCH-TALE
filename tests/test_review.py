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


def _new_draft(client):
    resp = client.post(
        "/author/stories/graytower/nodes/new",
        data={"chapter": "9", "title": "审核用节点", "content": "正文"},
        follow_redirects=False,
    )
    return resp.headers["location"].split("/")[3]


def _edit(client, node_id, status, follow=False):
    return client.post(
        f"/author/nodes/{node_id}/edit",
        data={
            "chapter": "9",
            "title": "审核用节点",
            "status": status,
            "content": "正文",
        },
        follow_redirects=follow,
    )


def test_draft_cannot_publish_directly(client):
    node_id = _new_draft(client)
    resp = _edit(client, node_id, "published")
    assert resp.status_code == 400
    assert "状态迁移不合法" in resp.text


def test_draft_to_review_to_published(client):
    node_id = _new_draft(client)
    assert _edit(client, node_id, "needs_review").status_code == 303
    assert _edit(client, node_id, "published").status_code == 303

    page = client.get(f"/author/nodes/{node_id}/edit")
    assert "已发布" in page.text


def test_review_can_be_rejected_back_to_draft(client):
    node_id = _new_draft(client)
    _edit(client, node_id, "needs_review")
    assert _edit(client, node_id, "draft").status_code == 303

    page = client.get(f"/author/nodes/{node_id}/edit")
    assert "草稿" in page.text