import re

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


def _take_step(client, choice_id):
    with client.stream("GET", f"/api/choose/{choice_id}") as resp:
        resp.read()


def _first_rollback_target(html):
    match = re.search(r'/read/rollback/([0-9a-f]{32})', html)
    return match.group(1) if match else None


def _create_draft_node(client):
    resp = client.post(
        "/author/stories/graytower/nodes/new",
        data={"chapter": "5", "title": "草稿章", "content": "还没发布。"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    return resp.headers["location"].split("/")[3]


def test_root_renders_landing_cards(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "我是读者" in resp.text
    assert "我是作者" in resp.text
    assert "/read/graytower-n1" in resp.text
    assert "3 个节点" in resp.text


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

    second = client.get("/read/graytower-n2")
    assert second.status_code == 200
    assert "set-cookie" not in second.headers


def test_reader_shows_undo_after_a_step(client):
    client.get("/read/graytower-n1")
    _take_step(client, "graytower-c1")

    page = client.get("/read/graytower-n2")
    assert "撤回一步" in page.text
    assert "/read/rollback/" in page.text


def test_timeline_lists_steps(client):
    client.get("/read/graytower-n1")
    _take_step(client, "graytower-c1")

    resp = client.get("/read/graytower-n2/timeline")
    assert resp.status_code == 200
    assert "分支时间线" in resp.text
    assert "推开铁门" in resp.text
    assert "灰塔" in resp.text
    assert resp.text.count("/read/rollback/") == 1


def test_rollback_switches_branch(client):
    client.get("/read/graytower-n1")
    _take_step(client, "graytower-c1")

    timeline = client.get("/read/graytower-n2/timeline")
    target = _first_rollback_target(timeline.text)
    assert target

    before = client.cookies.get("sw_branch")
    resp = client.post(f"/read/rollback/{target}", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/read/graytower-n1"

    after = client.cookies.get("sw_branch")
    assert after and after != before

    page = client.get("/read/graytower-n1")
    assert "残缺" in page.text


def test_rollback_rejects_other_branch(client):
    client.get("/read/graytower-n1")
    _take_step(client, "graytower-c1")

    other = TestClient(app, client=("127.0.0.1", 50000))
    other.get("/read/graytower-n1")
    _take_step(other, "graytower-c1")
    other_target = _first_rollback_target(
        other.get("/read/graytower-n2/timeline").text
    )
    assert other_target

    resp = client.post(f"/read/rollback/{other_target}", follow_redirects=False)
    assert resp.status_code == 404


def test_rollback_branch_has_no_undo(client):
    client.get("/read/graytower-n1")
    _take_step(client, "graytower-c1")

    timeline = client.get("/read/graytower-n2/timeline")
    target = _first_rollback_target(timeline.text)
    client.post(f"/read/rollback/{target}", follow_redirects=False)

    page = client.get("/read/graytower-n1")
    assert "残缺" in page.text
    assert "撤回一步" not in page.text


def test_draft_node_is_hidden(client):
    node_id = _create_draft_node(client)
    resp = client.get(f"/read/{node_id}")
    assert resp.status_code == 404


def test_choice_to_draft_is_pending(client):
    node_id = _create_draft_node(client)
    client.post(
        "/author/nodes/graytower-n1/choices/new",
        data={"text": "走进未发布的雪", "next_node_id": node_id, "sort_order": "9"},
        follow_redirects=False,
    )

    page = client.get("/read/graytower-n1")
    assert "走进未发布的雪" in page.text
    assert f"/read/{node_id}" not in page.text
    assert 'data-pending="1"' in page.text