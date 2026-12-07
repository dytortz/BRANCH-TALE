"""D10.5b：EmpathyCritic —— 共情四维审校。

四维：具体（感官细节）、代价（失去了什么）、不可逆、克制（不直说情绪）。
输出 JSON：scores / summary / issues / conflicts。
"""
from __future__ import annotations

import time

from app.agents.base import AgentResult, extract_json, normalize_conflicts
from app.services import llm

SYSTEM_PROMPT = (
    "你是叙事共情审校。只输出 JSON 对象，不要解释、不要 Markdown 代码块。"
    "你按四个维度给正文打分（1~5），并说明理由。"
)

AXES = ("concrete", "cost", "irreversible", "restraint")


def build_messages(context: dict, text: str) -> list[dict]:
    user = "\n".join(
        [
            f"主题：{context.get('theme') or ''}",
            f"本章要完成的取舍：{context.get('chapter_goal') or ''}",
            "",
            "待审正文：",
            text,
            "",
            "评分标准：",
            "- concrete 具体：有可感知的动作/声音/温度/物件，而不是概括。",
            "- cost 代价：读者能看见这个选择失去了什么。",
            "- irreversible 不可逆：这一步之后不能反悔。",
            "- restraint 克制：没有直说情绪、没有强行升华。",
            "",
            "只输出：",
            '{"scores": {"concrete": 1, "cost": 1, "irreversible": 1, "restraint": 1}, '
            '"summary": "本章 180 字以内摘要", "issues": ["..."], "conflicts": []}',
        ]
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _scores(raw) -> dict[str, int]:
    values = raw if isinstance(raw, dict) else {}
    out: dict[str, int] = {}
    for axis in AXES:
        try:
            score = int(values.get(axis, 3))
        except (TypeError, ValueError):
            score = 3
        out[axis] = max(1, min(5, score))
    return out


async def run(context: dict, text: str) -> AgentResult:
    started = time.perf_counter()
    try:
        raw = await llm.generate_text(
            build_messages(context, text), max_tokens=1500
        )
    except llm.LLMError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult("critic", {}, latency, "failed", str(exc)[:200])

    latency = int((time.perf_counter() - started) * 1000)
    data = extract_json(raw) or {}

    scores = _scores(data.get("scores"))
    summary = str(data.get("summary") or "").strip() or text[:180]
    issues = [str(i) for i in (data.get("issues") or []) if str(i).strip()]
    conflicts = normalize_conflicts(data.get("conflicts"))

    low = [axis for axis, score in scores.items() if score < 3]
    very_low = [axis for axis, score in scores.items() if score < 2]
    for axis in low:
        severity = "high" if axis in very_low else "mid"
        conflicts.append(
            {
                "severity": severity,
                "type": "empathy",
                "message": f"{axis} 维度得分 {scores[axis]}",
                "evidence": {"axis": axis, "score": scores[axis]},
                "dedup_key": f"empathy:{axis}",
                "agent": "critic",
            }
        )

    for conflict in conflicts:
        conflict.setdefault("agent", "critic")

    return AgentResult(
        "critic",
        {
            "scores": scores,
            "summary": summary,
            "issues": issues,
            "conflicts": conflicts,
        },
        latency,
        "ok",
    )
