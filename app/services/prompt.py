"""D4：拼 prompt。纯函数，不碰网络、不碰 DB。"""
from __future__ import annotations

SYSTEM_PROMPT = (
    "你是一个中文互动叙事的续写作者。"
    "你只写故事本身：不要解释、不要总结、不要提「选项」「读者」「AI」这类词。"
    "保持原文的人称、语气与节奏，不引入新人物、不改变既有设定。"
    "篇幅 300~500 字，1~3 段，段落之间空一行。"
)


def build_messages(
    *,
    premise: str,
    node_title: str,
    node_tail: str,
    choice_text: str,
) -> list[dict]:
    user = (
        f"故事前提：{premise or '（未提供）'}\n"
        f"当前章节：{node_title or '（未提供）'}\n"
        f"当前正文结尾（节选）：\n{node_tail or '（空）'}\n\n"
        f"读者刚刚选择了：{choice_text}\n\n"
        "请从当前正文结尾处自然接续，写出这一段接下来发生的事。"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]