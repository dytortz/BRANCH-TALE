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
    monkeypatch.setattr(settings, "author_password", "")  # 本机免口令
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


def _create_node(client, **overrides):
    payload = {
        "chapter": "3",
        "title": "塔下的门",
        "content": "新的一章。\n\n雪停了。",
    }
    payload.update(overrides)
    return client.post(
        "/author/stories/graytower/nodes/new",
        data=payload,
        follow_redirects=False,
    )


def test_workbench_lists_story(client):
    resp = client.get("/author")
    assert resp.status_code == 200
    assert "灰塔" in resp.text
    assert "节点列表" in resp.text


def test_nodes_list_shows_all_nodes(client):
    resp = client.get("/author/stories/graytower")
    assert resp.status_code == 200
    assert "门后的雪" in resp.text
    assert "已发布" in resp.text


def test_create_node_redirects_to_editor(client):
    resp = _create_node(client)
    assert resp.status_code == 303
    location = resp.headers["location"]
    assert location.startswith("/author/nodes/")

    page = client.get(location)
    assert page.status_code == 200
    assert "塔下的门" in page.text
    assert "草稿" in page.text

    listing = client.get("/author/stories/graytower")
    assert "塔下的门" in listing.text


def test_create_node_requires_title(client):
    resp = _create_node(client, title="")
    assert resp.status_code == 400
    assert "标题不能为空" in resp.text


def test_review_then_publish(client):
    created = _create_node(client)
    node_id = created.headers["location"].split("/")[3]

    reviewed = client.post(
        f"/author/nodes/{node_id}/edit",
        data={
            "chapter": "3",
            "title": "塔下的门",
            "status": "needs_review",
            "content": "雪停了。",
        },
        follow_redirects=False,
    )
    assert reviewed.status_code == 303

    published = client.post(
        f"/author/nodes/{node_id}/edit",
        data={
            "chapter": "3",
            "title": "塔下的门",
            "status": "published",
            "content": "雪停了。",
        },
        follow_redirects=True,
    )
    assert published.status_code == 200
    assert "已保存" in published.text
    assert "已发布" in published.text


def test_create_choice_on_node(client):
    resp = client.post(
        "/author/nodes/graytower-n1/choices/new",
        data={"text": "回头看那扇门", "next_node_id": "graytower-n2", "sort_order": "4"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    page = client.get("/author/nodes/graytower-n1/edit")
    assert "回头看那扇门" in page.text


def test_create_choice_requires_text(client):
    resp = client.post(
        "/author/nodes/graytower-n1/choices/new",
        data={"text": "", "next_node_id": ""},
        follow_redirects=False,
    )
    assert resp.status_code == 400
    assert "选择文本不能为空" in resp.text


def test_update_choice(client):
    resp = client.post(
        "/author/choices/graytower-c1/edit",
        data={"text": "推门而入", "next_node_id": "graytower-n3", "sort_order": "1"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    page = client.get("/author/nodes/graytower-n1/edit")
    assert "推门而入" in page.text


def test_delete_choice(client):
    resp = client.post("/author/choices/graytower-c2/delete", follow_redirects=False)
    assert resp.status_code == 303

    page = client.get("/author/nodes/graytower-n1/edit")
    assert "沿塔基顺时针绕行" not in page.text

def _fake_draft_llm(monkeypatch):
    async def fake_generate(messages, **kwargs):
        system = messages[0]["content"]
        if "角色状态" in system:
            return '{"characters": {}, "deltas": [], "conflicts": []}'
        return '{"title": "门后的雪", "text": "门后是雪。", "conflicts": []}'

    monkeypatch.setattr("app.services.llm.generate_text", fake_generate)


def test_draft_choice_creates_draft_node(client, monkeypatch):
    _fake_draft_llm(monkeypatch)

    resp = client.post("/author/choices/graytower-c3/draft", follow_redirects=False)
    assert resp.status_code == 303
    location = resp.headers["location"]
    assert "drafted=1" in location
    node_id = location.split("/")[3]

    page = client.get(location)
    assert page.status_code == 200
    assert "AI 草稿" in page.text
    assert "门后是雪" in page.text

    # 草稿节点对读者仍不可见
    assert client.get(f"/read/{node_id}").status_code == 404


def test_draft_skips_when_choice_has_next(client, monkeypatch):
    _fake_draft_llm(monkeypatch)

    resp = client.post("/author/choices/graytower-c1/draft", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/author/nodes/graytower-n2/edit"