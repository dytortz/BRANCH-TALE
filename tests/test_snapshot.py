import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import BranchSnapshot
from app.seed import seed_demo
from app.services import snapshot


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


def test_ensure_branch_creates_root(session):
    branch_id, snap = snapshot.ensure_branch(session, "graytower-n1", None)
    assert branch_id and len(branch_id) == 32
    assert snap.parent_snapshot_id is None
    assert snap.choice_id is None
    assert snap.node_id == "graytower-n1"
    assert snap.path_json == ["graytower-n1"]
    assert snap.character_state_json == snapshot.DEFAULT_CHARACTERS


def test_ensure_branch_reuses_latest(session):
    branch_id, first = snapshot.ensure_branch(session, "graytower-n1", None)
    same_branch, second = snapshot.ensure_branch(session, "graytower-n1", branch_id)
    assert same_branch == branch_id
    assert second.id == first.id


def test_record_step_appends_path_and_parent(session):
    branch_id, root = snapshot.ensure_branch(session, "graytower-n1", None)
    step, deltas = snapshot.record_step(
        session,
        parent=root,
        story_id=root.story_id,
        choice_id="graytower-c1",
        target_node_id="graytower-n2",
    )
    assert step.branch_id == branch_id
    assert step.parent_snapshot_id == root.id
    assert step.node_id == "graytower-n2"
    assert step.path_json == ["graytower-n1", "graytower-n2"]
    assert step.character_state_json["守塔人"]["memory"] == "松动"
    assert deltas == [
        {"character": "守塔人", "field": "memory", "from": "残缺", "to": "松动"}
    ]
    assert step.created_at > root.created_at


def test_memory_progresses_and_caps(session):
    _, root = snapshot.ensure_branch(session, "graytower-n1", None)
    first, _ = snapshot.record_step(
        session, parent=root, story_id=root.story_id,
        choice_id="graytower-c1", target_node_id="graytower-n2",
    )
    second, _ = snapshot.record_step(
        session, parent=first, story_id=root.story_id,
        choice_id="graytower-c5", target_node_id="graytower-n1",
    )
    third, _ = snapshot.record_step(
        session, parent=second, story_id=root.story_id,
        choice_id="graytower-c1", target_node_id="graytower-n2",
    )
    assert second.character_state_json["守塔人"]["memory"] == "清晰"
    assert third.character_state_json["守塔人"]["memory"] == "清晰"  # 到顶不再变
    rows = session.exec(
        select(BranchSnapshot).where(BranchSnapshot.branch_id == root.branch_id)
    ).all()
    assert len(rows) == 4


def test_branch_history_is_ordered(session):
    branch_id, root = snapshot.ensure_branch(session, "graytower-n1", None)
    first, _ = snapshot.record_step(
        session, parent=root, story_id=root.story_id,
        choice_id="graytower-c1", target_node_id="graytower-n2",
    )
    second, _ = snapshot.record_step(
        session, parent=first, story_id=root.story_id,
        choice_id="graytower-c5", target_node_id="graytower-n1",
    )
    history = snapshot.branch_history(session, branch_id)
    assert [h.id for h in history] == [root.id, first.id, second.id]
    assert snapshot.parent_of(session, second).id == first.id
    assert snapshot.parent_of(session, root) is None


def test_rollback_derives_new_branch(session):
    branch_id, root = snapshot.ensure_branch(session, "graytower-n1", None)
    first, _ = snapshot.record_step(
        session, parent=root, story_id=root.story_id,
        choice_id="graytower-c1", target_node_id="graytower-n2",
    )

    new_branch, snap = snapshot.rollback_to(session, root)

    assert new_branch != branch_id
    assert snap.parent_snapshot_id == root.id
    assert snap.node_id == "graytower-n1"
    assert snap.choice_id is None
    assert snap.path_json == ["graytower-n1"]
    assert snap.character_state_json == root.character_state_json

    # 旧分支原样保留：root + first 两步
    assert len(snapshot.branch_history(session, branch_id)) == 2
    assert len(snapshot.branch_history(session, new_branch)) == 1