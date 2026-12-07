import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.models import Story
from app.services import states


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        s.add(Story(id="s1", title="测试作品", premise=""))
        s.commit()
        yield s


def test_save_and_previous_state(session):
    saved = states.save_state(
        session,
        "s1",
        1,
        {
            "time": "夜",
            "place": "塔顶",
            "items": {"灯油": "半罐", "柴": "四天"},
            "people": {"孩子": "塔下"},
            "open_actions": ["他要去挑油"],
        },
    )
    assert saved is True

    row = states.previous_state(session, "s1", 2)
    assert row is not None
    digest = states.state_digest(row)
    assert "时间：夜" in digest
    assert "灯油=半罐" in digest
    assert "挑油" in digest


def test_no_previous_state_before_first_chapter(session):
    assert states.previous_state(session, "s1", 1) is None


def test_empty_state_not_saved(session):
    assert states.save_state(session, "s1", 3, {}) is False
