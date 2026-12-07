"""D10：Agent 公共工具：JSON 抽取、冲突规范化、结果结构。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentResult:
    name: str
    output: dict
    latency_ms: int
    status: str  # ok | failed
    error: str | None = None


def extract_json(text: str) -> dict | None:
    """从模型输出里抠出第一个 JSON 对象；容忍 ```json 代码块与前后废话。"""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def normalize_conflicts(raw: object) -> list[dict]:
    """把模型给的冲突列表洗成固定结构；缺字段、非法 severity 都降级处理。"""
    if not isinstance(raw, list):
        return []

    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        message = str(item.get("message", "")).strip()
        if not message:
            continue

        severity = str(item.get("severity", "low")).lower()
        if severity not in {"low", "mid", "high"}:
            severity = "low"

        conflict_type = str(item.get("type", "unknown"))
        evidence = item.get("evidence")
        if not isinstance(evidence, dict):
            evidence = {}

        out.append(
            {
                "severity": severity,
                "type": conflict_type,
                "message": message,
                "evidence": evidence,
                "dedup_key": str(
                    item.get("dedup_key") or f"{conflict_type}:{message[:40]}"
                ),
            }
        )
    return out