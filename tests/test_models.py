from datetime import datetime

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import BranchSnapshot, Choice, Node, Story

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


def _seed(session: Session) -> tuple[str, str, str]:
    story = Story(title="灰塔", premise="守塔人丢失了自己的名字。")
    session.add(story)
    session.commit()

    node = Node(
        story_id=story.id,
        chapter=1,
        title="第一章 · 灰塔",
        prewritten_content="他记得灰。",
    )
    session.add(node)
    session.commit()

    choice = Choice(
        node_id=node.id,
        text="推开铁门",
        preconditions_json={},
        sort_order=1,
    )
    session.add(choice)
    session.commit()

    return story.id, node.id, choice.id


def test_snapshot_json_roundtrip():
    SQLModel.metadata.create_all(engine)

    with Session(engine) as s:
        story_id, node_id, choice_id = _seed(s)
        s.add(
            BranchSnapshot(
                story_id=story_id,
                branch_id="b1",
                node_id=node_id,
                choice_id=choice_id,
                path_json=[{"node_id": node_id, "choice_id": None}],
                character_state_json={"lin": {"mood": "calm", "knows": 1}},
                world_flags_json={"gate_open": True},
            )
        )
        s.commit()

    with Session(engine) as s:
        got = s.exec(select(BranchSnapshot)).one()
        assert got.path_json == [{"node_id": node_id, "choice_id": None}]
        assert got.character_state_json == {"lin": {"mood": "calm", "knows": 1}}
        assert got.world_flags_json == {"gate_open": True}
        assert isinstance(got.created_at, datetime)