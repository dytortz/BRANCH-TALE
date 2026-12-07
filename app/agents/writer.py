"""D10.5b：ChapterWriter —— 按章写 4000~6000 字正文。

输出纯文本（不是 JSON）：长文塞 JSON 容易被截断或转义出错。
D15：写入前检查循环复读；命中则重写一次，仍坏则判失败。
"""
from __future__ import annotations

import time

from app.agents.base import AgentResult
from app.services import llm, quality

SYSTEM_PROMPT = (
    "你是长篇互动小说的作者。"
    "只输出正文本身：不要标题、不要序号、不要解释、不要 Markdown。"
    "写具体的动作、声音、温度与物件；不要直接解说人物的情绪。"
    "每一段都要让读者感到「有人要失去什么」。"
)


def build_messages(context: dict, target_words: int) -> list[dict]:
    lines = [
        f"主题：{context.get('theme') or '（未提供）'}",
        f"基调：{context.get('tone') or ''}",
        f"禁忌：{context.get('taboos') or ''}",
    ]
    if context.get("style_anchor"):
        lines.append(
            f"语调样本（模仿其密度与节奏，不要照抄）：\n{context['style_anchor']}"
        )
    lines.append("")

    facts = context.get("facts") or []
    if facts:
        lines.append("必须遵守的世界设定：")
        lines.extend(f"- {fact}" for fact in facts)
        lines.append("")

    if context.get("previous_summary"):
        lines.append(f"前情摘要：{context['previous_summary']}")
        lines.append("")

    foreshadows = context.get("open_foreshadows") or []
    if foreshadows:
        lines.append("尚未回收的伏笔（能自然呼应就呼应，不要硬塞）：")
        lines.extend(f"- {item}" for item in foreshadows)
        lines.append("")

    if context.get("previous_state"):
        lines.append(
            f"上一章结束时的状态（必须保持一致）：{context['previous_state']}"
        )
        lines.append("")

    banned = context.get("banned_sentences") or []
    if banned:
        lines.append("以下句子已经在别的章节出现过，禁止复用：")
        lines.extend(f"- {sentence}" for sentence in banned[:20])
        lines.append("")

    lines.extend(
        [
            f"本章：第 {context.get('chapter_number')} 章《{context.get('chapter_title')}》",
            f"本章要完成的取舍：{context.get('chapter_goal') or ''}",
            f"目标篇幅：约 {target_words} 字，3~6 段。",
            "",
            "直接写正文。",
        ]
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n".join(lines)},
    ]


def _clean(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
    if text.startswith("第") and "章" in text[:10]:
        first_break = text.find("\n")
        if first_break > 0:
            text = text[first_break + 1 :].strip()
    return text


async def _call(messages: list[dict], budget: int) -> str:
    return await llm.generate_text(messages, max_tokens=budget)


async def run(context: dict, *, target_words: int = 4000) -> AgentResult:
    started = time.perf_counter()
    budget = min(8192, max(2000, int(target_words * 2)))
    messages = build_messages(context, target_words)

    try:
        raw = await _call(messages, budget)
    except llm.LLMError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult("writer", {}, latency, "failed", str(exc)[:200])

    text = _clean(raw)
    metrics = quality.loop_metrics(text)

    # D15：整段复读就重写一次
    if quality.is_degenerate(metrics):
        retry_messages = messages + [
            {
                "role": "user",
                "content": (
                    "上一版出现整段重复或对话循环。请重写本章："
                    "同一句式不超过两次，禁止复读，保持同样的密度与克制。"
                ),
            }
        ]
        try:
            retry_text = _clean(await _call(retry_messages, budget))
            retry_metrics = quality.loop_metrics(retry_text)
            if not quality.is_degenerate(retry_metrics):
                text, metrics = retry_text, retry_metrics
        except llm.LLMError:
            pass

    metrics = quality.loop_metrics(text)
    if quality.is_degenerate(metrics):
        latency = int((time.perf_counter() - started) * 1000)
        return AgentResult(
            "writer",
            {"text": text, "loop": metrics},
            latency,
            "failed",
            "文本出现循环重复",
        )

    # D17：跨章句复用检查
    banned = set(context.get("banned_sentences") or [])
    if banned:
        reused = [s for s in quality.sentences(text) if s in banned]
        if reused:
            retry_messages = messages + [
                {
                    "role": "user",
                    "content": (
                        "上一版复用了这些已经出现过的句子，请重写，"
                        "一句都不要再用：\n" + "\n".join(reused[:10])
                    ),
                }
            ]
            try:
                retry_text = _clean(await _call(retry_messages, budget))
                if not quality.is_degenerate(quality.loop_metrics(retry_text)):
                    text = retry_text
            except llm.LLMError:
                pass

    # 20 万字最怕「每章只写两千字」：明显偏短时补一次扩写
    if len(text) < int(target_words * 0.7):
        retry_messages = messages + [
            {
                "role": "user",
                "content": (
                    f"上一版只有 {len(text)} 字。请扩写到不少于 {target_words} 字，"
                    "保持同样的密度与克制，不要靠重复凑字数。"
                ),
            }
        ]
        try:
            longer = _clean(await _call(retry_messages, budget))
            if len(longer) > len(text) and not quality.is_degenerate(
                quality.loop_metrics(longer)
            ):
                text = longer
        except llm.LLMError:
            pass

    latency = int((time.perf_counter() - started) * 1000)
    if len(text) < 200:
        return AgentResult("writer", {"text": text}, latency, "failed", "正文过短")

    return AgentResult(
        "writer",
        {"text": text, "chars": len(text), "loop": quality.loop_metrics(text)},
        latency,
        "ok",
    )
