"""D4：进程内缓存。缓存整个回放包（D-006），不是纯文本。

D4 只做最朴素的字典：TTL / single-flight / 抖动是 D14。

注意：这里暴露的是**模块级函数**，所以调用方一律写
    from app.services import cache
    cache.get(key) / cache.set(key, packet) / cache.clear()
不要把实例命名为 cache，否则 from app.services import cache 拿到的
是模块对象，不是实例。
"""
from __future__ import annotations

from typing import Any

from app.config import settings

_STORE: dict[str, dict[str, Any]] = {}


def cache_key(story_id: str, node_id: str, choice_id: str) -> str:
    """键里带三个版本号：改 prompt / 换模型 / 改图，旧缓存自动失效。"""
    return (
        f"story:{story_id}:node:{node_id}:choice:{choice_id}"
        f":g{settings.graph_version}:p{settings.prompt_version}:m{settings.model_version}"
    )


def get(key: str) -> dict[str, Any] | None:
    return _STORE.get(key)


def set(key: str, packet: dict[str, Any]) -> None:  # noqa: A001 - 有意与 cache.set 同名
    _STORE[key] = packet


def clear() -> None:
    _STORE.clear()


def size() -> int:
    return len(_STORE)