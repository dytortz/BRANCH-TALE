import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.db import get_session
from app.main import app
from app.seed import seed_demo


@pytest.fixture()
def client():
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
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _create_node(client, **overrides):
    payload = {
        "chapter": "3",
        "title": "塔下的门",
        "status": "draft",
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

    listing = client.get("/author/stories/graytower")
    assert "塔下的门" in listing.text


def test_create_node_requires_title(client):
    resp = _create_node(client, title="")
    assert resp.status_code == 400
    assert "标题不能为空" in resp.text


def test_update_node_and_publish(client):
    created = _create_node(client, status="draft")
    location = created.headers["location"]
    node_id = location.split("/")[3]

    resp = client.post(
        f"/author/nodes/{node_id}/edit",
        data={
            "chapter": "4",
            "title": "雪停之后",
            "status": "published",
            "content": "雪停了。",
        },
        follow_redirects=True,  # 跟随 303 到编辑页，才能看到「已保存」
    )
    assert resp.status_code == 200
    assert "雪停之后" in resp.text
    assert "已保存" in resp.text

    listing = client.get("/author/stories/graytower")
    assert "雪停之后" in listing.text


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