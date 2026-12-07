"""D14：长篇评测。

四类指标：
- 重复率：跨章 8-gram 重复比例 + 跨章重复句；
- 共情：从 AgentRun（critic）里聚合四维分数；
- 结局可达：从入口按已发布选择做 BFS；
- 一致性：可选 LLM judge（逐章比对事实/前情），产生 issue 列表。
"""
from __future__ import annotations

import re
from collections import Counter

from sqlmodel import Session, select

from app.agents import judge
from app.models import AgentRun, Chapter, Choice, Ending, Node

NGRAM = 8
AXES = ("concrete", "cost", "irreversible", "restraint")


def _compact(text: str) -> str:
    return "".join((text or "").split())


def ngrams(text: str, n: int = NGRAM) -> set[str]:
    compact = _compact(text)
    return {compact[i : i + n] for i in range(max(0, len(compact) - n + 1))}


def repetition_rate(texts: list[str], n: int = NGRAM) -> float:
    """所有章 n-gram 里，出现在 >=2 章的比例（0~1）。"""
    grams = [ngrams(text, n) for text in texts]
    total = sum(len(g) for g in grams)
    if total == 0:
        return 0.0
    counts: Counter[str] = Counter()
    for g in grams:
        counts.update(g)
    duplicated = sum(
        1 for g in grams for gram in g if counts[gram] > 1
    )
    return duplicated / total


def repeated_sentences(texts: list[str], limit: int = 10) -> list[str]:
    counts: Counter[str] = Counter()
    for text in texts:
        for sentence in re.split(r"[。！？\n]", text or ""):
            sentence = sentence.strip()
            if len(sentence) >= 10:
                counts[sentence] += 1
    return [s for s, c in counts.most_common(limit) if c >= 2]


def chapters_with_text(session: Session, story_id: str) -> list[Chapter]:
    rows = session.exec(
        select(Chapter).where(Chapter.story_id == story_id).order_by(Chapter.number)
    ).all()
    return [c for c in rows if c.node_id]


def _texts(session: Session, chapters: list[Chapter]) -> list[str]:
    out: list[str] = []
    for chapter in chapters:
        node = session.get(Node, chapter.node_id)
        if node:
            out.append(node.prewritten_content or "")
    return out


def aggregate_empathy(session: Session, story_id: str) -> dict:
    chapters = chapters_with_text(session, story_id)
    node_ids = [c.node_id for c in chapters]
    if not node_ids:
        return {}

    runs = session.exec(
        select(AgentRun).where(
            AgentRun.node_id.in_(node_ids), AgentRun.agent_name == "critic"
        )
    ).all()

    totals = {axis: 0 for axis in AXES}
    count = 0
    for run in runs:
        scores = (run.output_json or {}).get("scores") or {}
        if not isinstance(scores, dict):
            continue
        count += 1
        for axis in AXES:
            try:
                totals[axis] += int(scores.get(axis, 0))
            except (TypeError, ValueError):
                pass

    if count == 0:
        return {}
    return {axis: round(totals[axis] / count, 2) for axis in AXES} | {
        "chapters": count
    }


def reachable_endings(session: Session, story_id: str) -> dict:
    nodes = session.exec(
        select(Node).where(Node.story_id == story_id, Node.status == "published")
    ).all()
    published = {n.id: n for n in nodes}
    if not published:
        return {}

    entry = min(published.values(), key=lambda n: (n.chapter, n.created_at))

    adjacency: dict[str, list[str]] = {}
    for node in published.values():
        rows = session.exec(select(Choice).where(Choice.node_id == node.id)).all()
        adjacency[node.id] = [
            c.next_node_id
            for c in rows
            if c.next_node_id and c.next_node_id in published
        ]

    seen = {entry.id}
    stack = [entry.id]
    while stack:
        current = stack.pop()
        for nxt in adjacency.get(current, []):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)

    out: dict[str, bool] = {}
    for ending in session.exec(
        select(Ending).where(Ending.story_id == story_id)
    ).all():
        out[ending.key] = bool(
            ending.node_id and ending.node_id in published and ending.node_id in seen
        )
    return out


async def _judge_chapters(
    session: Session, chapters: list[Chapter], facts: list[str]
) -> list[dict]:
    issues: list[dict] = []
    previous = ""
    for chapter in chapters:
        node = session.get(Node, chapter.node_id)
        text = node.prewritten_content if node else ""
        result = await judge.run(
            {
                "theme": "",
                "previous_summary": previous,
                "chapter_text": text,
                "facts": facts,
            },
            chapter.title,
        )
        if result.status == "ok":
            issues.extend(result.output.get("issues", []))
        previous = chapter.summary or previous
    return issues


async def evaluate_story(
    session: Session, story_id: str, *, judge_chapters: bool = False
) -> dict:
    chapters = chapters_with_text(session, story_id)
    texts = _texts(session, chapters)
    chars = [len("".join(t.split())) for t in texts]

    data = {
        "story_id": story_id,
        "chapters": len(chapters),
        "chars": sum(chars),
        "avg_chars": round(sum(chars) / len(chars)) if chars else 0,
        "repetition_rate": round(repetition_rate(texts), 4),
        "repeated_sentences": repeated_sentences(texts),
        "empathy": aggregate_empathy(session, story_id),
        "endings_reachable": reachable_endings(session, story_id),
        "consistency_issues": [],
    }

    if judge_chapters:
        data["consistency_issues"] = await _judge_chapters(session, chapters, [])

    return data


def render_report(data: dict) -> str:
    lines = [
        f"# 评测报告 · {data['story_id']}",
        "",
        "## 规模",
        "",
        f"- 章节：{data['chapters']}",
        f"- 总字数：{data['chars']}",
        f"- 单章均字：{data['avg_chars']}",
        "",
        "## 重复",
        "",
        f"- 跨章 8-gram 重复率：{data['repetition_rate']:.2%}",
    ]
    for sentence in data["repeated_sentences"]:
        lines.append(f"- 重复句：{sentence}")

    lines += ["", "## 共情四维（均值）", ""]
    empathy = data.get("empathy") or {}
    if empathy:
        for axis, value in empathy.items():
            if axis != "chapters":
                lines.append(f"- {axis}: {value}")
        lines.append(f"- 样本章数：{empathy.get('chapters')}")
    else:
        lines.append("- 暂无数据")

    lines += ["", "## 结局可达", ""]
    for key, reachable in data["endings_reachable"].items():
        lines.append(f"- {key}: {'可达' if reachable else '不可达'}")

    issues = data.get("consistency_issues") or []
    lines += ["", "## 一致性", ""]
    if not issues:
        lines.append("- 未运行 judge 或未发现问题")
    for issue in issues:
        lines.append(f"- [{issue['severity']}] {issue['message']}")

    return "\n".join(lines) + "\n"
