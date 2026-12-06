import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings
from app.db import get_session
from app.main import app
from app.seed import seed_demo
from app.services import auth


@pytest.fixture()
def make_client():
    clients = []

    def factory(host="127.0.0.1"):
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
        c = TestClient(app, client=(host, 50000))
        clients.append(c)
        return c

    try:
        yield factory
    finally:
        app.dependency_overrides.clear()


def test_locked_author_redirects_to_login(make_client, monkeypatch):
    monkeypatch.setattr(settings, "author_password", "s3cret")
    client = make_client()
    resp = client.get("/author", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/author/login")


def test_login_with_wrong_password(make_client, monkeypatch):
    monkeypatch.setattr(settings, "author_password", "s3cret")
    client = make_client()
    resp = client.post(
        "/author/login", data={"password": "nope"}, follow_redirects=False
    )
    assert resp.status_code == 400
    assert "口令不对" in resp.text


def test_login_then_access(make_client, monkeypatch):
    monkeypatch.setattr(settings, "author_password", "s3cret")
    client = make_client()
    resp = client.post(
        "/author/login", data={"password": "s3cret"}, follow_redirects=False
    )
    assert resp.status_code == 303
    assert client.cookies.get(auth.COOKIE_NAME)
    assert client.get("/author").status_code == 200


def test_logout_clears_cookie(make_client, monkeypatch):
    monkeypatch.setattr(settings, "author_password", "s3cret")
    client = make_client()
    client.post("/author/login", data={"password": "s3cret"})
    resp = client.post("/author/logout", follow_redirects=False)
    assert resp.status_code == 303
    assert client.get("/author", follow_redirects=False).status_code == 303


def test_empty_password_allows_local(make_client, monkeypatch):
    monkeypatch.setattr(settings, "author_password", "")
    client = make_client("127.0.0.1")
    assert client.get("/author").status_code == 200


def test_empty_password_denies_remote(make_client, monkeypatch):
    monkeypatch.setattr(settings, "author_password", "")
    client = make_client("10.0.0.9")
    resp = client.get("/author", follow_redirects=False)
    assert resp.status_code == 403