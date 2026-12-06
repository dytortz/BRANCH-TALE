import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.seed import seed_demo
from app.services import rag


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        seed_demo(s)
        yield s


def test_retrieve_returns_relevant_rule(session):
    rag.ensure_index(session, "graytower")
    hits = rag.retrieve("graytower", "塔火 真名 说出来 熄灭", top_k=3)
    assert hits
    assert "graytower-f5" in {h.id for h in hits}


def test_fact_type_filter(session):
    rag.ensure_index(session, "graytower")
    hits = rag.retrieve("graytower", "塔火", top_k=5, fact_types=["rule"])
    assert hits
    assert all(h.fact_type == "rule" for h in hits)


def test_ensure_index_idempotent(session):
    assert rag.ensure_index(session, "graytower") == 10
    assert rag.ensure_index(session, "graytower") == 10
    assert len(rag.retrieve("graytower", "灰塔 台阶", top_k=1)) == 1


def test_unknown_story_returns_empty(session):
    rag.ensure_index(session, "graytower")
    assert rag.retrieve("nope", "塔火", top_k=3) == []