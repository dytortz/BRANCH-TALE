"""阅读器只读视图：把 ORM 对象压成模板能直接用的数据。

这层存在的原因：routers 不许写业务（ARCHITECTURE §2），模板也不应该碰 session。
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session, select

from app.models import BranchSnapshot, Choice, Node, Story


@dataclass(frozen=True)
class ChoiceView:
    id: str
    text: str
    next_node_id: str | None

    @property
    def is_pending(self) -> bool:
        return self.next_node_id is None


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
    session: Session, node_id: str, snapshot: BranchSnapshot
) -> ReaderView | None:
    node = session.get(Node, node_id)
    if node is None:
        return None

    story = session.get(Story, node.story_id)
    choices = session.exec(
        select(Choice)
        .where(Choice.node_id == node.id)
        .order_by(Choice.sort_order, Choice.created_at)
    ).all()

    paragraphs = [p.strip() for p in node.prewritten_content.split("\n\n") if p.strip()]
    char_count = len("".join(node.prewritten_content.split()))

    return ReaderView(
        story_title=story.title if story else "未命名故事",
        story_premise=story.premise if story else "",
        node_id=node.id,
        chapter=node.chapter,
        title=node.title,
        paragraphs=paragraphs,
        choices=[
            ChoiceView(id=c.id, text=c.text, next_node_id=c.next_node_id)
            for c in choices
        ],
        char_count=char_count,
        characters=snapshot.character_state_json or {},
        branch_short=snapshot.branch_id[:8],
    )