"""D16：Fact & Foreshadow Extracter —— 章后抽取新事实与伏笔。"""
from __future__ import annotations

import time

from app.agents.base import AgentResult, extract_json
from app.services import llm

SYSTEM_PROMPT = (
    "你是长篇小说的设定与伏笔抽取器。只输出 JSON 对象，不要解释、不要 Markdown 代码块。"
    "抽取要克制：只记录值得长期记住的设定，不要复述情节。"
)


def build_messages(context: dict) -> list[dict]:
    lines = [
        f"本章标题：{context.get('chapter_title') or ''}",
        "本章正文：",
        context.get("chapter_text") or "",
        "",
    ]

    existing = context.get("existing_facts") or []
    if existing:
        lines.append("已记录的事实（不要重复抽取）：")
        lines.extend(f"- {fact}" for fact in existing[:30])
        lines.append("")

    open_keys = context.get("open_keys") or []
    if open_keys:
        lines.append("尚未回收的伏笔 key：")
        lines.extend(f"- {key}" for key in open_keys)
        lines.append("")

    lines.extend(
        [
            "请抽取：",
            "- facts：本章新出现、值得长期记住的设定（人物 / 地点 / 规则 / 时间线 / 物品），0~3 条；",
            "- foreshadows：本章新埋下的伏笔（key 用英文短横线，note 一句话，planned_payoff 可空），0~2 条；",
            "- paid_keys：本章回收了上面哪个伏笔（填 key，没有就空数组）；",
            "- state：本章结束那一刻的状态快照（时间、地点、关键物件数量、人物位置、尚未完成的动作）。",
            "",
            '只输出：{"facts": [{"fact_type": "character|place|rule|timeline|item", '
            '"subject": "...", "content": "..."}], '
            '"foreshadows": [{"key": "...", "note": "...", "planned_payoff": "..."}], '
            '"paid_keys": [], '
            '"state": {"time": "清晨|白天|黄昏|夜", "place": "...", '
            '"items": {"灯油": "半罐"}, "people": {"孩子": "塔下"}, '
            '"open_actions": ["他要去挑油"]}}',
        ]
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(lines)},
    ]


def _facts(raw) -> list[dict]:
    out: list[dict] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if len(content) < 6:
            continue
        out.append(
            {
                "fact_type": str(item.get("fact_type") or "rule"),
                "subject": str(item.get("subject") or "")[:40],
                "content": content,
            }
        )
    return out


def _foreshadows(raw) -> list[dict]:
    out: list[dict] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        note = str(item.get("note") or "").strip()
        if not key or not note:
            continue
        out.append(
            {
                "key": key,
                "note": note,
                "planned_payoff": str(item.get("planned_payoff") or ""),
            }
        )
    return out


async def run(context: dict) -> AgentResult:
    started = time.perf_counter()
    try:
        raw = await llm.generate_text(
            build_messages(context),
            max_tokens=1500,
            temperature=0.3,
            response_format={"type": "json_object"},
        )
    except llm.LLMError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult("extractor", {}, latency, "failed", str(exc)[:200])

    latency = int((time.perf_counter() - started) * 1000)
    data = extract_json(raw)
    if data is None:
        return AgentResult("extractor", {}, latency, "failed", "响应不是 JSON")

    paid = data.get("paid_keys")
    if not isinstance(paid, list):
        paid = []

    return AgentResult(
        "extractor",
        {
            "facts": _facts(data.get("facts")),
            "foreshadows": _foreshadows(data.get("foreshadows")),
            "paid_keys": [str(key) for key in paid if str(key).strip()],
            "state": _state(data.get("state")),
        },
        latency,
        "ok",
    )


def _state(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    items = raw.get("items") if isinstance(raw.get("items"), dict) else {}
    people = raw.get("people") if isinstance(raw.get("people"), dict) else {}
    actions = raw.get("open_actions") if isinstance(raw.get("open_actions"), list) else []
    return {
        "time": str(raw.get("time") or ""),
        "place": str(raw.get("place") or ""),
        "items": {str(k): str(v) for k, v in items.items()},
        "people": {str(k): str(v) for k, v in people.items()},
        "open_actions": [str(a) for a in actions if str(a).strip()],
    }
