"""D10：PlotAgent —— 产出「下一段正文 + 章节标题 + 它自己发现的冲突」。"""
from __future__ import annotations

import time

from app.agents.base import AgentResult, extract_json, normalize_conflicts
from app.services import llm

SYSTEM_PROMPT = (
    "你是互动叙事的情节作者。"
    "只输出 JSON 对象，不要解释、不要 Markdown 代码块。"
)


def build_messages(context: dict) -> list[dict]:
    lines = [f"故事前提：{context.get('premise') or '（未提供）'}"]

    facts = context.get("facts") or []
    if facts:
        lines.append("相关世界设定（必须遵守，不得与之矛盾）：")
        lines.extend(f"- {fact}" for fact in facts)
        lines.append("")

    lines.extend(
        [
            f"当前章节：{context.get('node_title') or '（未提供）'}",
            "当前正文结尾（节选）：",
            context.get("node_tail") or "（空）",
            "",
            f"读者刚刚选择了：{context.get('choice_text') or ''}",
            "",
            "请写出接下来这一段。只输出下面这个 JSON：",
            '{"title": "不超过 12 字的章节标题", "text": "300~500 字正文，1~3 段", "conflicts": []}',
            'conflicts 元素格式：{"severity": "low|mid|high", "type": "...", "message": "...", "evidence": {}, "dedup_key": "..."}；没有就给空数组。',
        ]
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(lines)},
    ]


async def run(context: dict) -> AgentResult:
    started = time.perf_counter()
    try:
        raw = await llm.generate_text(
            build_messages(context), max_tokens=1200
        )
    except llm.LLMError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult("plot", {}, latency, "failed", str(exc)[:200])

    latency = int((time.perf_counter() - started) * 1000)
    data = extract_json(raw) or {}

    text = str(data.get("text") or raw).strip()
    title = str(
        data.get("title") or f"AI 草稿：{(context.get('choice_text') or '')[:10]}"
    ).strip()

    conflicts = normalize_conflicts(data.get("conflicts"))
    for conflict in conflicts:
        conflict["agent"] = "plot"

    return AgentResult(
        "plot",
        {"title": title, "text": text, "conflicts": conflicts},
        latency,
        "ok",
    )