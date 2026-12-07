"""D10：冲突合并（纯函数）+ Gate（纯函数）。

Gate 是 ARCHITECTURE §2 的「纯函数」：输入 conflicts，输出 release/review/degrade，
可表驱动单测，后续 D13 加 WorldAgent 时不用改这里。
"""
from __future__ import annotations

SEVERITY_ORDER = {"low": 0, "mid": 1, "high": 2}


def merge_conflicts(*groups: list[dict]) -> list[dict]:
    """按 dedup_key 合并，保留最高 severity；输出按严重度降序。"""
    best: dict[str, dict] = {}

    for group in groups:
        for conflict in group or []:
            key = conflict.get("dedup_key") or (
                f"{conflict.get('type', 'unknown')}:{conflict.get('message', '')[:40]}"
            )
            current = best.get(key)
            if current is None or SEVERITY_ORDER[conflict["severity"]] > SEVERITY_ORDER[
                current["severity"]
            ]:
                best[key] = conflict

    return sorted(
        best.values(),
        key=lambda c: (-SEVERITY_ORDER[c["severity"]], c["dedup_key"]),
    )


def gate(conflicts: list[dict]) -> str:
    """release / review / degrade。规则表：有 high 降级，有 mid 待审，否则放行。"""
    severities = {conflict["severity"] for conflict in conflicts}
    if "high" in severities:
        return "degrade"
    if "mid" in severities:
        return "review"
    return "release"