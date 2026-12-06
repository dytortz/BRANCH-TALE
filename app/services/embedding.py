"""D9：中文友好的确定性向量（字 bigram 哈希，256 维，L2 归一化）。

为什么不用 Chroma 默认 EF：all-MiniLM 是英文模型，对中文语义弱
（见 ENVIRONMENT §6 的风险记录）。
为什么不用 embedding API：D9 不引入网络依赖；D11 用评测集对比后再替换。
替换点只有 embed()/embed_many()，Chroma 层不用动。
"""
from __future__ import annotations

import hashlib
import math
import re

EMBED_DIM = 256

_CJK = re.compile(r"[\u4e00-\u9fff]")


def _features(text: str) -> list[str]:
    compact = re.sub(r"\s+", "", text.lower())
    feats: list[str] = []
    for i in range(len(compact) - 1):
        pair = compact[i : i + 2]
        feats.append(("c:" if _CJK.search(pair) else "g:") + pair)
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        feats.append("w:" + word)
    return feats


def embed(text: str) -> list[float]:
    vec = [0.0] * EMBED_DIM
    for feat in _features(text):
        digest = int(hashlib.md5(feat.encode("utf-8")).hexdigest(), 16)
        sign = 1.0 if (digest >> 8) & 1 else -1.0
        vec[digest % EMBED_DIM] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed_many(texts: list[str]) -> list[list[float]]:
    return [embed(t) for t in texts]