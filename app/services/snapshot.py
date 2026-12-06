"""D5 分支快照 + D6 回退。

不变量（ARCHITECTURE §4）：
1. 快照只增不改：这里只有 add + commit，没有 update。
2. path_json 长度 == 走过的步数，末尾元素 == 当前 node_id。
3. 回退派生新快照：parent 指向目标，branch_id 不同（D-002）。
4. 同一 branch_id 的 created_at 严格递增（_created_after 兜底）。
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlmodel import Session, select

from app.models import BranchSnapshot, Node, utcnow

COOKIE_NAME = "sw_branch"
COOKIE_MAX_AGE = 60 * 60 * 24 * 30

DEFAULT_CHARACTERS: dict = {"守塔人": {"memory": "残缺"}}
MEMORY_STAGES = ("残缺", "松动", "清晰")


def new_branch_id() -> str:
    return uuid4().hex


def latest_snapshot(session: Session, branch_id: str) -> BranchSnapshot | None:
    stmt = (
        select(BranchSnapshot)
        .where(BranchSnapshot.branch_id == branch_id)
        .order_by(BranchSnapshot.created_at.desc())
        .limit(1)
    )
    return session.exec(stmt).first()


def branch_history(session: Session, branch_id: str) -> list[BranchSnapshot]:
    """按时间升序的整条分支，时间线页面用。"""
    stmt = (
        select(BranchSnapshot)
        .where(BranchSnapshot.branch_id == branch_id)
        .order_by(BranchSnapshot.created_at)
    )
    return list(session.exec(stmt).all())


def parent_of(session: Session, snap: BranchSnapshot) -> BranchSnapshot | None:
    if not snap.parent_snapshot_id:
        return None
    return session.get(BranchSnapshot, snap.parent_snapshot_id)


def _created_after(parent: BranchSnapshot) -> datetime:
    """同一分支内严格递增：时钟回拨或同微秒时不至于乱序。"""
    now = utcnow()
    parent_at = parent.created_at
    if parent_at.tzinfo is None:  # 极端情况下 SQLite 读回 naive
        parent_at = parent_at.replace(tzinfo=timezone.utc)
    return now if now > parent_at else parent_at + timedelta(microseconds=1)


def _root(session: Session, node: Node, branch_id: str) -> BranchSnapshot:
    snap = BranchSnapshot(
        story_id=node.story_id,
        branch_id=branch_id,
        parent_snapshot_id=None,
        node_id=node.id,
        choice_id=None,
        path_json=[node.id],
        character_state_json=deepcopy(DEFAULT_CHARACTERS),
        world_flags_json={},
    )
    session.add(snap)
    session.commit()
    session.refresh(snap)
    return snap


def ensure_branch(
    session: Session, node_id: str, branch_id: str | None
) -> tuple[str, BranchSnapshot] | None:
    """拿当前分支的最新快照；没有分支就为这个节点建一条起点快照。"""
    node = session.get(Node, node_id)
    if node is None:
        return None

    if branch_id and len(branch_id) <= 64:
        snap = latest_snapshot(session, branch_id)
        if snap is not None:
            return branch_id, snap
        branch_id = None  # cookie 还在但库里没有 → 重新开一条

    branch_id = branch_id or new_branch_id()
    return branch_id, _root(session, node, branch_id)


def _next_memory(current: str) -> str:
    if current not in MEMORY_STAGES:
        return MEMORY_STAGES[0]
    idx = MEMORY_STAGES.index(current)
    return MEMORY_STAGES[min(idx + 1, len(MEMORY_STAGES) - 1)]


def step_deltas(parent: BranchSnapshot) -> list[dict]:
    """D5 的占位规则：每走一步，守塔人的 memory 前进一格。

    D10 接 CharacterAgent 后，这里换成 Agent 输出的结构化 delta，
    事件格式不变（state_update.deltas 的元素带 character/field/from/to）。
    """
    chars = parent.character_state_json or {}
    current = (chars.get("守塔人") or {}).get("memory", MEMORY_STAGES[0])
    nxt = _next_memory(current)
    return [{"character": "守塔人", "field": "memory", "from": current, "to": nxt}]


def apply_deltas(characters: dict, deltas: list[dict]) -> dict:
    out = deepcopy(characters or {})
    for d in deltas:
        field = d.get("field")
        if not field:
            continue
        out.setdefault(d.get("character", "守塔人"), {})[field] = d.get("to")
    return out


def record_step(
    session: Session,
    *,
    parent: BranchSnapshot,
    story_id: str,
    choice_id: str,
    target_node_id: str,
) -> tuple[BranchSnapshot, list[dict]]:
    """追加一步：派生新快照，旧快照一字不动。"""
    deltas = step_deltas(parent)
    snap = BranchSnapshot(
        story_id=story_id,
        branch_id=parent.branch_id,
        parent_snapshot_id=parent.id,
        node_id=target_node_id,
        choice_id=choice_id,
        path_json=[*parent.path_json, target_node_id],
        character_state_json=apply_deltas(parent.character_state_json, deltas),
        world_flags_json=deepcopy(parent.world_flags_json or {}),
        created_at=_created_after(parent),
    )
    session.add(snap)
    session.commit()
    session.refresh(snap)
    return snap, deltas


def rollback_to(
    session: Session, target: BranchSnapshot
) -> tuple[str, BranchSnapshot]:
    """回退 = 从目标快照派生一条新分支（D-002）。

    旧分支一个字节都不动；新分支的 parent 指向目标，path/状态照抄，
    choice_id 置空（这一步是「回来的」不是「选出来的」）。
    """
    new_id = new_branch_id()
    snap = BranchSnapshot(
        story_id=target.story_id,
        branch_id=new_id,
        parent_snapshot_id=target.id,
        node_id=target.node_id,
        choice_id=None,
        path_json=list(target.path_json),
        character_state_json=deepcopy(target.character_state_json),
        world_flags_json=deepcopy(target.world_flags_json or {}),
    )
    session.add(snap)
    session.commit()
    session.refresh(snap)
    return new_id, snap