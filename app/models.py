from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Column, Index
from sqlmodel import Field, SQLModel


def new_id() -> str:
    return uuid4().hex

def utcnow() -> datetime:
    """统一返回「带时区」的 UTC 时间。

    sqlmodel 0.0.50 起，datetime 字段默认映射为 UTCDateTime：
    写入必须是 aware（否则抛 ValueError），读取时若库里没有时区会自动补回 UTC。
    所以这里不能去掉 tzinfo。
    """
    return datetime.now(timezone.utc)
# 踩的坑   def utcnow() -> datetime:
#     """全库统一 naive UTC。
#
#     SQLite 不保存时区信息，读回来一定是 naive。如果写入时用 aware，
#     后面和读出来的值比较就会抛 "can't compare offset-naive and offset-aware"。
#     所以：入库存 naive UTC，出站展示时再转 Asia/Shanghai。
#     """
#     return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- 主表 ----------

class Story(SQLModel, table=True):
    __tablename__ = "story"

    id: str = Field(default_factory=new_id, primary_key=True)
    title: str
    premise: str = ""
    world_version: int = 1
    graph_version: int = 1
    created_at: datetime = Field(default_factory=utcnow)


class Node(SQLModel, table=True):
    __tablename__ = "node"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id")
    chapter: int
    title: str
    prewritten_content: str = ""
    # draft | published | needs_review
    status: str = "published"
    # author | plot_agent
    source: str = "author"
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (Index("ix_node_story_chapter", "story_id", "chapter"),)


class Choice(SQLModel, table=True):
    __tablename__ = "choice"

    id: str = Field(default_factory=new_id, primary_key=True)
    node_id: str = Field(foreign_key="node.id", index=True)
    text: str
    next_node_id: str | None = Field(default=None, foreign_key="node.id")
    preconditions_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    sort_order: int = 0
    created_at: datetime = Field(default_factory=utcnow)


class WorldFact(SQLModel, table=True):
    __tablename__ = "world_fact"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id")
    # character | place | rule | timeline | item
    fact_type: str
    subject: str = ""
    content: str
    embedding_id: str | None = None
    content_hash: str = ""
    version: int = 1
    status: str = "active"
    created_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (Index("ix_fact_story_type", "story_id", "fact_type"),)


# ---------- 从表 ----------

class BranchSnapshot(SQLModel, table=True):
    __tablename__ = "branch_snapshot"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id")
    # 一个分支走多步 => 多个快照共享同一个 branch_id
    branch_id: str = Field(index=True)
    parent_snapshot_id: str | None = None
    node_id: str = Field(foreign_key="node.id")
    choice_id: str | None = None
    path_json: list[dict[str, Any]] = Field(sa_column=Column(JSON, nullable=False))
    character_state_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    world_flags_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    schema_version: int = 1
    created_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (
        Index("ix_snapshot_story_branch", "story_id", "branch_id"),
        Index("ix_snapshot_branch_created", "branch_id", "created_at"),
    )


class AgentRun(SQLModel, table=True):
    __tablename__ = "agent_run"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id")
    # 日志表故意不对 node 建外键：删节点时不该被日志卡住
    node_id: str = ""
    branch_id: str = ""
    trace_id: str = ""
    agent_name: str
    input_digest: str = ""
    output_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    # ok | failed | degraded
    status: str = "ok"
    latency_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    prompt_version: str = ""
    error: str | None = None
    created_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (
        Index("ix_run_node", "node_id"),
        Index("ix_run_branch", "branch_id"),
        Index("ix_run_created", "created_at"),
    )


class Conflict(SQLModel, table=True):
    __tablename__ = "conflict"

    id: str = Field(default_factory=new_id, primary_key=True)
    agent_run_id: str = Field(foreign_key="agent_run.id", index=True)
    # low | mid | high
    severity: str
    type: str
    dedup_key: str = ""
    message: str
    evidence_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    resolved: bool = False
    created_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (Index("ix_conflict_resolved", "resolved"),)


class RequestLog(SQLModel, table=True):
    __tablename__ = "request_log"

    id: str = Field(default_factory=new_id, primary_key=True)
    branch_id: str = ""
    node_id: str = ""
    trace_id: str = ""
    cache_hit: bool = False
    degraded: bool = False
    # release | review | degrade
    gate_result: str = ""
    ttft_ms: int = 0
    total_ms: int = 0
    tokens: int = 0
    created_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (Index("ix_reqlog_created", "created_at"),)

# ---------- D10.5：长篇流水线 ----------

class StoryBible(SQLModel, table=True):
    """故事圣经：主题、基调、禁忌、风格锚点。生成 prompt 的第一段都从这里取。"""
    __tablename__ = "story_bible"

    story_id: str = Field(foreign_key="story.id", primary_key=True)
    theme: str = ""
    tone: str = ""
    taboos: str = ""
    style_anchor: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Chapter(SQLModel, table=True):
    __tablename__ = "chapter"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id", index=True)
    number: int
    title: str
    goal: str = ""
    summary: str = ""
    node_id: str | None = Field(default=None, foreign_key="node.id")
    ending_key: str = ""          # 非空 = 这一章是某个结局的落点
    status: str = "planned"       # planned | written
    created_at: datetime = Field(default_factory=utcnow)

    __table_args__ = (Index("ix_chapter_story_number", "story_id", "number"),)


class Ending(SQLModel, table=True):
    __tablename__ = "ending"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id", index=True)
    key: str                      # 稳定标识，如 "ashes"
    title: str
    epitaph: str = ""             # 一句余味
    loses: str = ""               # 这个结局失去了什么
    keeps: str = ""               # 保住了什么
    node_id: str | None = Field(default=None, foreign_key="node.id")
    status: str = "planned"       # planned | published
    created_at: datetime = Field(default_factory=utcnow)


class ChoiceEffect(SQLModel, table=True):
    """选择的代价。D10.5 只存与展示，状态结算在 D12/D13。"""
    __tablename__ = "choice_effect"

    choice_id: str = Field(foreign_key="choice.id", primary_key=True)
    cost_note: str = ""
    effects_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    irreversible: bool = False


class Foreshadow(SQLModel, table=True):
    """D16：伏笔台账。埋在哪章、是否回收。"""
    __tablename__ = "foreshadow"

    id: str = Field(default_factory=new_id, primary_key=True)
    story_id: str = Field(foreign_key="story.id", index=True)
    key: str
    note: str
    chapter_number: int = 0
    planned_payoff: str = ""
    status: str = "open"  # open | paid
    created_at: datetime = Field(default_factory=utcnow)


class ChapterState(SQLModel, table=True):
    """D17：章末状态快照（时间 / 地点 / 物件 / 人物位置 / 未完成动作）。"""
    __tablename__ = "chapter_state"

    story_id: str = Field(foreign_key="story.id", primary_key=True)
    chapter_number: int = Field(primary_key=True)
    time_label: str = ""
    place: str = ""
    items_json: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    people_json: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    open_actions_json: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False)
    )
    created_at: datetime = Field(default_factory=utcnow)
