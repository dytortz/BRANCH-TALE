import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import Choice, Node, Story, WorldFact
from app.seed import (
    DELIBERATE_CONTRADICTION_IDS,
    EXPECTED_COUNTS,
    STORY_ID,
    content_hash,
    seed_demo,
)


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # 内存库必须 StaticPool，否则每个连接一个新库
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def test_seed_counts(session):
    assert seed_demo(session) == EXPECTED_COUNTS


def test_seed_is_idempotent(session):
    assert seed_demo(session) == EXPECTED_COUNTS
    assert seed_demo(session) == EXPECTED_COUNTS  # 再跑一次不能翻倍
    assert len(session.exec(select(Node)).all()) == 3


def test_story_has_three_published_nodes(session):
    seed_demo(session)
    story = session.get(Story, STORY_ID)
    assert story is not None and story.title == "灰塔"
    nodes = session.exec(
        select(Node).where(Node.story_id == STORY_ID).order_by(Node.chapter)
    ).all()
    assert [n.chapter for n in nodes] == [1, 2, 2]
    assert {n.status for n in nodes} == {"published"}
    assert all(n.prewritten_content.strip() for n in nodes)


def test_choices_are_consistent(session):
    seed_demo(session)
    node_ids = {n.id for n in session.exec(select(Node)).all()}
    choices = session.exec(select(Choice)).all()
    assert len(choices) == 7
    assert all(c.node_id in node_ids for c in choices)
    assert all(c.next_node_id is None or c.next_node_id in node_ids for c in choices)
    # 三条「作者还没写」的断头分支，留给 D3 的 SSE 去生成
    assert sum(1 for c in choices if c.next_node_id is None) == 3
    assert all(c.preconditions_json == {} for c in choices)


def test_facts_have_hash_and_types(session):
    seed_demo(session)
    facts = session.exec(select(WorldFact)).all()
    assert len(facts) == 10
    assert {f.fact_type for f in facts} == {
        "character",
        "place",
        "rule",
        "timeline",
        "item",
    }
    assert all(f.content_hash == content_hash(f.content) for f in facts)
    assert len({f.content_hash for f in facts}) == 10
    assert all(f.status == "active" for f in facts)


def test_deliberate_contradiction_pair(session):
    """D13 的靶子必须在种子里。改了它，对抗校验就没东西可测。"""
    seed_demo(session)
    rule, timeline = (session.get(WorldFact, fid) for fid in DELIBERATE_CONTRADICTION_IDS)
    assert rule is not None and timeline is not None
    assert rule.fact_type == "rule" and timeline.fact_type == "timeline"
    assert "熄灭" in rule.content
    assert "燃烧至今" in timeline.content