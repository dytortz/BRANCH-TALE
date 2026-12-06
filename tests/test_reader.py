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
        yield TestClient(app)  # 不用 with，避免触发 lifespan 去碰真实库
    finally:
        app.dependency_overrides.clear()


def test_root_redirects_to_first_node(client):
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 307
    assert resp.headers["location"] == "/read/graytower-n1"


def test_reader_renders_prose_and_choices(client):
    resp = client.get("/read/graytower-n1")
    assert resp.status_code == 200
    html = resp.text
    assert "灰塔" in html
    assert "他记得灰。" in html
    assert html.count("data-choice-id=") == 3
    assert "推开铁门" in html
    assert "沿塔基顺时针绕行" in html


def test_pending_choice_is_marked(client):
    resp = client.get("/read/graytower-n1")
    assert 'data-pending="1"' in resp.text
    assert "作者还没写这一章" in resp.text


def test_unknown_node_returns_404(client):
    resp = client.get("/read/does-not-exist")
    assert resp.status_code == 404
    assert "没有这一章" in resp.text


def test_static_css_is_served(client):
    resp = client.get("/static/reader.css")
    assert resp.status_code == 200
    assert "text/css" in resp.headers["content-type"]

def test_reader_renders_state_sidebar(client):
    resp = client.get("/read/graytower-n1")
    assert resp.status_code == 200
    assert "故事状态" in resp.text
    assert "残缺" in resp.text
    assert "sw_branch=" in resp.headers.get("set-cookie", "")


def test_reader_keeps_existing_branch_cookie(client):
    first = client.get("/read/graytower-n1")
    assert "sw_branch=" in first.headers.get("set-cookie", "")

    second = client.get("/read/graytower-c2".replace("c2", "n2"))
    assert second.status_code == 200
    assert "set-cookie" not in second.headers  # 已有分支，不再下发