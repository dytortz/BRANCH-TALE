"""D15：文本质量闸门（生成期）。

模型在长章里会「复读」：同一句对话循环几十次。评测阶段能抓到，但那时已经落库；
这里在写入之前判断，坏了就重写一次，再坏就判失败，避免污染长篇。
"""
from __future__ import annotations

import re
from collections import Counter

SENT_MIN = 8
NGRAM = 8


def sentences(text: str, min_len: int = SENT_MIN) -> list[str]:
    parts = re.split(r"[。！？\n]", text or "")
    return [p.strip() for p in parts if len(p.strip()) >= min_len]


def _sentences(text: str) -> list[str]:
    return sentences(text)


def loop_metrics(text: str) -> dict:
    sentences = _sentences(text)
    total = len(sentences)
    counts = Counter(sentences)
    max_repeat = max(counts.values(), default=0)
    duplicated = sum(c - 1 for c in counts.values() if c > 1)
    sentence_rate = duplicated / total if total else 0.0

    compact = "".join((text or "").split())
    grams = [
        compact[i : i + NGRAM]
        for i in range(max(0, len(compact) - NGRAM + 1))
    ]
    counts_ng = Counter(grams)
    total_ng = len(grams)
    dup_ng = sum(c - 1 for c in counts_ng.values() if c > 1)
    ngram_rate = dup_ng / total_ng if total_ng else 0.0

    return {
        "max_sentence_repeat": max_repeat,
        "sentence_repeat_rate": round(sentence_rate, 3),
        "ngram_repeat_rate": round(ngram_rate, 3),
    }


def is_degenerate(
    metrics: dict,
    *,
    max_repeat: int = 3,
    sentence_rate: float = 0.15,
    ngram_rate: float = 0.15,
) -> bool:
    return (
        metrics.get("max_sentence_repeat", 0) > max_repeat
        or metrics.get("sentence_repeat_rate", 0.0) > sentence_rate
        or metrics.get("ngram_repeat_rate", 0.0) > ngram_rate
    )
