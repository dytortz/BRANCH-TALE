import asyncio

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app import orchestrator
from app.models import AgentRun, Choice, Conflict, Node
from app.seed import seed_demo
from app.services import llm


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


def _fake_llm(monkeypatch, *, plot_json, char_json):
    async def fake_generate(messages, **kwargs):
        system = messages[0]["content"]
        return char_json if "角色状态" in system else plot_json

    monkeypatch.setattr(llm, "generate_text", fake_generate)


def test_draft_creates_node_runs_and_links(session, monkeypatch):
    _fake_llm(
        monkeypatch,
        plot_json='{"title": "门后的雪", "text": "门后是雪。", "conflicts": []}',
        char_json='{"characters": {"守塔人": {"memory": "松动"}}, "deltas": [], "conflicts": []}',
    )
    node = session.get(Node, "graytower-n1")
    choice = session.get(Choice, "graytower-c3")

    result = asyncio.run(
        orchestrator.draft_choice(session, node=node, choice=choice, facts=["设定"])
    )

    assert result.degraded is False
    assert result.gate == "release"
    assert result.node is not None
    assert result.node.status == "draft"
    assert result.node.prewritten_content == "门后是雪。"
    assert session.get(Choice, "graytower-c3").next_node_id == result.node.id

    runs = session.exec(
        select(AgentRun).where(AgentRun.node_id == result.node.id)
    ).all()
    assert len(runs) == 2
    assert {r.agent_name for r in runs} == {"plot", "character"}


def test_high_conflict_degrades_without_node(session, monkeypatch):
    _fake_llm(
        monkeypatch,
        plot_json=(
            '{"title": "x", "text": "门后是雪。", '
            '"conflicts": [{"severity": "high", "type": "rule", '
            '"message": "与塔火规则矛盾", "evidence": {}, "dedup_key": "fire-rule"}]}'
        ),
        char_json='{"characters": {}, "deltas": [], "conflicts": []}',
    )
    node = session.get(Node, "graytower-n1")
    choice = session.get(Choice, "graytower-c3")

    result = asyncio.run(orchestrator.draft_choice(session, node=node, choice=choice))

    assert result.degraded is True
    assert result.gate == "degrade"
    assert result.node is None
    assert session.get(Choice, "graytower-c3").next_node_id is None

    conflicts = session.exec(select(Conflict)).all()
    assert len(conflicts) == 1
    assert conflicts[0].severity == "high"