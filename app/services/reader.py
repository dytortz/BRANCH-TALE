"""阅读器只读视图：把 ORM 对象压成模板能直接用的数据。

D8：读者端只认 published —— 草稿节点返回 None（404），
    指向草稿的选择降级为「待写」，不暴露草稿的存在性。
D10.5c：结局卡片、选择代价、结局清单。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from app.models import BranchSnapshot, Choice, ChoiceEffect, Ending, Node, Story
from app.services.snapshot import branch_history

SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass(frozen=True)
class ChoiceView:
    id: str
    text: str
    next_node_id: str | None
    cost_note: str = ""

    @property
    def is_pending(self) -> bool:
        return self.next_node_id is None


@dataclass(frozen=True)
class EndingView:
    title: str
    epitaph: str
    loses: str
    keeps: str


@dataclass(frozen=True)
class ReaderView:
    story_title: str
    story_premise: str
    node_id: str
    chapter: int
    title: str
    paragraphs: list[str]
    choices: list[ChoiceView]
    char_count: int
    characters: dict
    branch_short: str
    can_undo: bool
    undo_target_id: str | None
    ending: EndingView | None


@dataclass(frozen=True)
class TimelineStep:
    index: int
    snapshot_id: str
    node_id: str
    chapter: int
    title: str
    choice_text: str
    at: str
    is_current: bool


@dataclass(frozen=True)
class TimelineView:
    branch_short: str
    steps: list[TimelineStep]
    current_node_id: str


@dataclass(frozen=True)
class EndingRow:
    key: str
    title: str
    epitaph: str
    loses: str
    keeps: str
    reached: bool
    story_title: str = ""


def _fmt_time(value) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(SHANGHAI).strftime("%m-%d %H:%M")


def get_entry_node_id(session: Session) -> str | None:
    """读者入口：第一个已发布的节点（先按章节，再按创建时间）。"""
    stmt = (
        select(Node)
        .where(Node.status == "published")
        .order_by(Node.chapter, Node.created_at)
        .limit(1)
    )
    node = session.exec(stmt).first()
    return node.id if node else None


def get_reader_view(
    session: Session,
    node_id: str,
    current_snapshot: BranchSnapshot,
    parent_snapshot: BranchSnapshot | None,
) -> ReaderView | None:
    node = session.get(Node, node_id)
    if node is None or node.status != "published":
        return None

    story = session.get(Story, node.story_id)
    rows = session.exec(
        select(Choice)
        .where(Choice.node_id == node.id)
        .order_by(Choice.sort_order, Choice.created_at)
    ).all()

    choices: list[ChoiceView] = []
    for choice in rows:
        target = (
            session.get(Node, choice.next_node_id) if choice.next_node_id else None
        )
        visible = target is not None and target.status == "published"
        effect = session.get(ChoiceEffect, choice.id)
        choices.append(
            ChoiceView(
                id=choice.id,
                text=choice.text,
                next_node_id=choice.next_node_id if visible else None,
                cost_note=effect.cost_note if effect else "",
            )
        )

    ending = session.exec(
        select(Ending).where(Ending.node_id == node.id)
    ).first()
    ending_view = (
        EndingView(
            title=ending.title,
            epitaph=ending.epitaph,
            loses=ending.loses,
            keeps=ending.keeps,
        )
        if ending
        else None
    )

    paragraphs = [p.strip() for p in node.prewritten_content.split("\n\n") if p.strip()]
    char_count = len("".join(node.prewritten_content.split()))

    can_undo = (
        parent_snapshot is not None
        and parent_snapshot.branch_id == current_snapshot.branch_id
    )

    return ReaderView(
        story_title=story.title if story else "未命名故事",
        story_premise=story.premise if story else "",
        node_id=node.id,
        chapter=node.chapter,
        title=node.title,
        paragraphs=paragraphs,
        choices=choices,
        char_count=char_count,
        characters=current_snapshot.character_state_json or {},
        branch_short=current_snapshot.branch_id[:8],
        can_undo=can_undo,
        undo_target_id=parent_snapshot.id if can_undo else None,
        ending=ending_view,
    )


def get_endings_view(session: Session, branch_id: str | None) -> list[EndingRow]:
    reached = (
        {snap.node_id for snap in branch_history(session, branch_id)}
        if branch_id
        else set()
    )
    rows: list[EndingRow] = []
    for ending in session.exec(select(Ending).order_by(Ending.created_at)).all():
        node = session.get(Node, ending.node_id) if ending.node_id else None
        if node is None or node.status != "published":
            continue
        story = session.get(Story, ending.story_id)
        rows.append(
            EndingRow(
                key=ending.key,
                title=ending.title,
                epitaph=ending.epitaph,
                loses=ending.loses,
                keeps=ending.keeps,
                reached=ending.node_id in reached,
                story_title=story.title if story else "未命名故事",
            )
        )
    return rows


def get_timeline_view(session: Session, branch_id: str) -> TimelineView | None:
    history = branch_history(session, branch_id)
    if not history:
        return None

    steps: list[TimelineStep] = []
    for index, snap in enumerate(history, start=1):
        node = session.get(Node, snap.node_id)
        choice = session.get(Choice, snap.choice_id) if snap.choice_id else None
        steps.append(
            TimelineStep(
                index=index,
                snapshot_id=snap.id,
                node_id=snap.node_id,
                chapter=node.chapter if node else 0,
                title=node.title if node else snap.node_id,
                choice_text=choice.text if choice else "",
                at=_fmt_time(snap.created_at),
                is_current=(index == len(history)),
            )
        )

    return TimelineView(
        branch_short=branch_id[:8],
        steps=steps,
        current_node_id=history[-1].node_id,
    )
