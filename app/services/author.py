"""D8：作者端读写服务 + 审核状态机。

routers 只做参数校验、跳转与错误码；表怎么查、状态怎么迁移都在这里。
"""
from __future__ import annotations

from app.models import AgentRun, Choice, Conflict, Node, Story, utcnow

from dataclasses import dataclass

from sqlmodel import Session, select

from app.models import Choice, Node, Story, utcnow

STATUSES = ("draft", "needs_review", "published")
STATUS_LABELS = {"draft": "草稿", "needs_review": "待审", "published": "已发布"}

# D8 审核状态机：当前状态 → 允许的下一状态（含自身，表示不改状态）
TRANSITIONS: dict[str, set[str]] = {
    "draft": {"draft", "needs_review"},
    "needs_review": {"needs_review", "published", "draft"},
    "published": {"published", "needs_review"},
}


@dataclass(frozen=True)
class StoryStats:
    story: Story
    node_count: int
    published_count: int
    review_count: int
    choice_count: int


@dataclass(frozen=True)
class NodeRow:
    id: str
    chapter: int
    title: str
    status: str
    status_label: str
    choice_count: int


@dataclass(frozen=True)
class ChoiceRow:
    id: str
    text: str
    next_node_id: str | None
    next_title: str
    sort_order: int


@dataclass(frozen=True)
class PublishedEntry:
    story_id: str
    title: str
    entry_node_id: str
    chapter_count: int


@dataclass(frozen=True)
class AuthorStats:
    story_count: int
    node_count: int
    review_count: int


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def allowed_statuses(current: str) -> list[str]:
    """给编辑页的下拉框用：当前状态 + 允许迁移到的状态。"""
    allowed = TRANSITIONS.get(current, {current})
    return [s for s in STATUSES if s in allowed]


def _check_status(status: str) -> str:
    if status not in STATUSES:
        raise ValueError("状态不合法")
    return status


def _check_transition(current: str, target: str) -> None:
    if target not in TRANSITIONS.get(current, {current}):
        raise ValueError(
            f"状态迁移不合法：{status_label(current)} → {status_label(target)}"
        )


def get_story(session: Session, story_id: str) -> Story | None:
    return session.get(Story, story_id)


def get_node(session: Session, node_id: str) -> Node | None:
    return session.get(Node, node_id)


def get_choice(session: Session, choice_id: str) -> Choice | None:
    return session.get(Choice, choice_id)


def list_nodes(session: Session, story_id: str) -> list[Node]:
    stmt = (
        select(Node)
        .where(Node.story_id == story_id)
        .order_by(Node.chapter, Node.created_at)
    )
    return list(session.exec(stmt).all())


def node_rows(session: Session, story_id: str) -> list[NodeRow]:
    rows: list[NodeRow] = []
    for node in list_nodes(session, story_id):
        count = len(
            session.exec(select(Choice.id).where(Choice.node_id == node.id)).all()
        )
        rows.append(
            NodeRow(
                id=node.id,
                chapter=node.chapter,
                title=node.title,
                status=node.status,
                status_label=status_label(node.status),
                choice_count=count,
            )
        )
    return rows


def choice_rows(session: Session, node_id: str) -> list[ChoiceRow]:
    stmt = (
        select(Choice)
        .where(Choice.node_id == node_id)
        .order_by(Choice.sort_order, Choice.created_at)
    )
    rows: list[ChoiceRow] = []
    for choice in session.exec(stmt).all():
        target = session.get(Node, choice.next_node_id) if choice.next_node_id else None
        rows.append(
            ChoiceRow(
                id=choice.id,
                text=choice.text,
                next_node_id=choice.next_node_id,
                next_title=target.title if target else "（未设置，读者点它会生成）",
                sort_order=choice.sort_order,
            )
        )
    return rows


def story_stats(session: Session, story: Story) -> StoryStats:
    nodes = list_nodes(session, story.id)
    node_ids = [n.id for n in nodes]
    choices = (
        session.exec(select(Choice.id).where(Choice.node_id.in_(node_ids))).all()
        if node_ids
        else []
    )
    return StoryStats(
        story=story,
        node_count=len(nodes),
        published_count=sum(1 for n in nodes if n.status == "published"),
        review_count=sum(1 for n in nodes if n.status == "needs_review"),
        choice_count=len(choices),
    )


def workbench(session: Session) -> list[StoryStats]:
    stories = list(session.exec(select(Story).order_by(Story.created_at)).all())
    return [story_stats(session, s) for s in stories]


def author_stats(session: Session) -> AuthorStats:
    stories = list(session.exec(select(Story)).all())
    nodes = list(session.exec(select(Node)).all())
    return AuthorStats(
        story_count=len(stories),
        node_count=len(nodes),
        review_count=sum(1 for n in nodes if n.status == "needs_review"),
    )


def published_entries(session: Session) -> list[PublishedEntry]:
    entries: list[PublishedEntry] = []
    for story in session.exec(select(Story).order_by(Story.created_at)).all():
        nodes = [
            n for n in list_nodes(session, story.id) if n.status == "published"
        ]
        if not nodes:
            continue
        entries.append(
            PublishedEntry(
                story_id=story.id,
                title=story.title,
                entry_node_id=nodes[0].id,
                chapter_count=len(nodes),
            )
        )
    return entries


def create_story(session: Session, *, title: str, premise: str) -> Story:
    if not title.strip():
        raise ValueError("作品标题不能为空")
    story = Story(title=title.strip(), premise=premise.strip())
    session.add(story)
    session.commit()
    session.refresh(story)
    return story


def update_story(
    session: Session, story: Story, *, title: str, premise: str
) -> Story:
    if not title.strip():
        raise ValueError("作品标题不能为空")
    story.title = title.strip()
    story.premise = premise.strip()
    session.add(story)
    session.commit()
    session.refresh(story)
    return story


def create_node(
    session: Session,
    story_id: str,
    *,
    chapter: int,
    title: str,
    content: str,
) -> Node:
    """新节点一律是草稿：要发布必须先提交审核（D8 状态机）。"""
    if not title.strip():
        raise ValueError("标题不能为空")
    if chapter < 1:
        raise ValueError("章节必须是正整数")

    node = Node(
        story_id=story_id,
        chapter=chapter,
        title=title.strip(),
        prewritten_content=content.strip(),
        status="draft",
        source="author",
    )
    session.add(node)
    session.commit()
    session.refresh(node)
    return node


def update_node(
    session: Session,
    node: Node,
    *,
    chapter: int,
    title: str,
    content: str,
    status: str,
) -> Node:
    if not title.strip():
        raise ValueError("标题不能为空")
    if chapter < 1:
        raise ValueError("章节必须是正整数")
    _check_status(status)
    _check_transition(node.status, status)

    node.chapter = chapter
    node.title = title.strip()
    node.prewritten_content = content.strip()
    node.status = status
    node.updated_at = utcnow()
    session.add(node)
    session.commit()
    session.refresh(node)
    return node


def next_sort_order(session: Session, node_id: str) -> int:
    rows = session.exec(select(Choice).where(Choice.node_id == node_id)).all()
    return max((c.sort_order for c in rows), default=0) + 1


def create_choice(
    session: Session,
    node: Node,
    *,
    text: str,
    next_node_id: str | None,
    sort_order: int | None = None,
) -> Choice:
    if not text.strip():
        raise ValueError("选择文本不能为空")
    choice = Choice(
        node_id=node.id,
        text=text.strip(),
        next_node_id=next_node_id or None,
        preconditions_json={},
        sort_order=sort_order if sort_order is not None else next_sort_order(session, node.id),
    )
    session.add(choice)
    session.commit()
    session.refresh(choice)
    return choice


def update_choice(
    session: Session,
    choice: Choice,
    *,
    text: str,
    next_node_id: str | None,
    sort_order: int,
) -> Choice:
    if not text.strip():
        raise ValueError("选择文本不能为空")
    choice.text = text.strip()
    choice.next_node_id = next_node_id or None
    choice.sort_order = sort_order
    session.add(choice)
    session.commit()
    session.refresh(choice)
    return choice


def delete_choice(session: Session, choice: Choice) -> None:
    session.delete(choice)
    session.commit()

def draft_summary(session: Session, node_id: str) -> dict:
    """AI 起草后给编辑页用的摘要：几次 AgentRun、几条冲突。"""
    runs = session.exec(select(AgentRun).where(AgentRun.node_id == node_id)).all()
    run_ids = [run.id for run in runs]
    conflicts = (
        session.exec(
            select(Conflict).where(Conflict.agent_run_id.in_(run_ids))
        ).all()
        if run_ids
        else []
    )
    return {
        "runs": len(runs),
        "conflicts": len(conflicts),
        "high": sum(1 for c in conflicts if c.severity == "high"),
    }