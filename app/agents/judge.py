"""D14：ContinuityJudge —— 逐章一致性审校（可选，贵）。

输入：前情摘要 + 本章正文 + 已发布的少量事实；
输出 JSON：{"verdict": "ok|warn|bad", "issues": [{severity,type,message,evidence,dedup_key}]}
"""
from __future__ import annotations

import time

from app.agents.base import AgentResult, extract_json, normalize_conflicts
from app.services import llm

SYSTEM_PROMPT = (
    "你是长篇小说的连续性审校。只输出 JSON 对象，不要解释、不要 Markdown 代码块。"
    "你检查：事实前后矛盾、人物状态突变、伏笔断裂、时空错位。"
    "没有发现问题就返回空 issues 与 verdict=ok。"
)


def build_messages(context: dict, chapter_title: str) -> list[dict]:
    lines = [
        f"前情摘要：{context.get('previous_summary') or '（无）'}",
        "",
        f"本章标题：{chapter_title}",
        "本章正文：",
        context.get("chapter_text") or "",
        "",
    ]
    facts = context.get("facts") or []
    if facts:
        lines.append("必须一致的世界设定：")
        lines.extend(f"- {fact}" for fact in facts)
        lines.append("")

    lines.append(
        '只输出：{"verdict": "ok|warn|bad", "issues": [{"severity": "low|mid|high", '
        '"type": "...", "message": "...", "evidence": {}, "dedup_key": "..."}]}'
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(lines)},
    ]


async def run(context: dict, chapter_title: str) -> AgentResult:
    started = time.perf_counter()
    try:
        raw = await llm.generate_text(
            build_messages(context, chapter_title),
            max_tokens=1200,
            temperature=0.2,
            response_format={"type": "json_object"},
        )
    except llm.LLMError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult("judge", {}, latency, "failed", str(exc)[:200])

    latency = int((time.perf_counter() - started) * 1000)
    data = extract_json(raw) or {}
    issues = normalize_conflicts(data.get("issues"))
    for issue in issues:
        issue.setdefault("agent", "judge")

    verdict = str(data.get("verdict") or ("warn" if issues else "ok")).lower()
    if verdict not in {"ok", "warn", "bad"}:
        verdict = "warn"

    return AgentResult(
        "judge",
        {"verdict": verdict, "issues": issues},
        latency,
        "ok",
    )
