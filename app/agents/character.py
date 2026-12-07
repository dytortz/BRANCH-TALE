"""D10：CharacterAgent —— 产出角色状态与 delta（不写库，交给编排层）。"""
from __future__ import annotations

import json
import time

from app.agents.base import AgentResult, extract_json, normalize_conflicts
from app.services import llm

SYSTEM_PROMPT = (
    "你是互动叙事的角色状态编辑。"
    "只输出 JSON 对象，不要解释、不要 Markdown 代码块。"
)


def build_messages(context: dict) -> list[dict]:
    characters = json.dumps(context.get("characters") or {}, ensure_ascii=False)
    lines = [
        f"故事前提：{context.get('premise') or '（未提供）'}",
        f"当前角色状态：{characters}",
    ]

    facts = context.get("facts") or []
    if facts:
        lines.append("相关世界设定（必须遵守）：")
        lines.extend(f"- {fact}" for fact in facts)

    lines.extend(
        [
            "",
            f"当前章节：{context.get('node_title') or ''}",
            "当前正文结尾：",
            context.get("node_tail") or "（空）",
            "",
            f"读者选择了：{context.get('choice_text') or ''}",
            "",
            "请判断这一步之后角色状态应该如何变化。只输出：",
            '{"characters": {"角色名": {"字段": "新值"}}, "deltas": [{"character": "角色名", "field": "字段", "from": "旧值", "to": "新值"}], "conflicts": []}',
            'conflicts 元素格式：{"severity": "low|mid|high", "type": "...", "message": "...", "evidence": {}, "dedup_key": "..."}。',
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
            build_messages(context), max_tokens=1000
        )
    except llm.LLMError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult("character", {}, latency, "failed", str(exc)[:200])

    latency = int((time.perf_counter() - started) * 1000)
    data = extract_json(raw) or {}

    characters = data.get("characters")
    if not isinstance(characters, dict):
        characters = {}
    deltas = data.get("deltas")
    if not isinstance(deltas, list):
        deltas = []

    conflicts = normalize_conflicts(data.get("conflicts"))
    for conflict in conflicts:
        conflict["agent"] = "character"

    return AgentResult(
        "character",
        {"characters": characters, "deltas": deltas, "conflicts": conflicts},
        latency,
        "ok",
    )