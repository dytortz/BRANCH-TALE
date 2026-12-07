"""D10.5：RoutePlanner —— 作者给主题与结局，它给出分卷/章节大纲与结局落点。

只规划，不写正文。输出 JSON：
{"volumes": [{"title": "...", "summary": "...", "chapters": [
   {"number": 1, "title": "...", "goal": "...", "ending_key": ""}
]}]}
"""
from __future__ import annotations

from app.agents.base import extract_json
from app.services import llm


class PlannerError(RuntimeError):
    pass


def build_messages(brief: dict, chapter_count: int) -> list[dict]:
    endings = brief.get("endings") or []
    ending_lines = [
        f'- key="{e.get("key")}" 标题「{e.get("title")}」：失去 {e.get("loses") or "未写"}；'
        f'保住 {e.get("keeps") or "未写"}；余味「{e.get("epitaph") or ""}」'
        for e in endings
    ]

    system = (
        "你是长篇互动小说的总规划师。只输出 JSON 对象，不要解释、不要 Markdown 代码块。"
        "你的任务是安排章节结构：让读者在若干重大选择上做取舍，最终走到不同结局。"
    )

    user = "\n".join(
        [
            f"作品：{brief.get('title') or '（未命名）'}",
            f"前提：{brief.get('premise') or ''}",
            f"主题：{brief.get('theme') or ''}",
            f"基调：{brief.get('tone') or ''}",
            f"禁忌：{brief.get('taboos') or ''}",
            "",
            "必须抵达的结局：",
            *ending_lines,
            "",
            f"请规划 {chapter_count} 章，分 3~4 卷。要求：",
            "- 章节 number 从 1 连续到 N；",
            "- 结局章在最后几章，ending_key 只能是上面列出的 key 或空字符串；",
            "- 每个结局至少有一章落点；",
            "- 每章 goal 用一句话说清「这一章要让读者做什么取舍」；",
            "- 章节标题不超过 12 字。",
            "",
            "只输出：",
            '{"volumes": [{"title": "...", "summary": "...", "chapters": '
            '[{"number": 1, "title": "...", "goal": "...", "ending_key": ""}]}]}',
        ]
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _normalize(data: dict, ending_keys: set[str]) -> list[dict]:
    volumes = data.get("volumes")
    if not isinstance(volumes, list) or not volumes:
        raise PlannerError("模型没有返回 volumes")

    chapters: list[dict] = []
    for volume in volumes:
        if not isinstance(volume, dict):
            continue
        for chapter in volume.get("chapters") or []:
            if not isinstance(chapter, dict):
                continue
            title = str(chapter.get("title") or "").strip()
            if not title:
                raise PlannerError("有章节缺少标题")
            ending_key = str(chapter.get("ending_key") or "").strip()
            if ending_key and ending_key not in ending_keys:
                raise PlannerError(f"未知的 ending_key：{ending_key}")
            chapters.append(
                {
                    "title": title,
                    "goal": str(chapter.get("goal") or "").strip(),
                    "ending_key": ending_key,
                    "volume": str(volume.get("title") or "").strip(),
                }
            )

    for index, chapter in enumerate(chapters, start=1):
        chapter["number"] = index
    return chapters


def _ensure_endings(chapters: list[dict], endings: list[dict]) -> list[str]:
    """模型经常漏写某个结局；补一节结局章，作者后续可改。返回补了哪些 key。"""
    used = {c["ending_key"] for c in chapters if c["ending_key"]}
    appended: list[str] = []

    for ending in endings:
        key = str(ending.get("key") or "").strip()
        if not key or key in used:
            continue
        chapters.append(
            {
                "title": str(ending.get("title") or key)[:12],
                "goal": "抵达结局：" + str(ending.get("epitaph") or "收束这条线"),
                "ending_key": key,
                "volume": "结局",
            }
        )
        appended.append(key)

    for index, chapter in enumerate(chapters, start=1):
        chapter["number"] = index
    return appended


def validate(chapters: list[dict], ending_keys: set[str], chapter_count: int) -> None:
    """章数是「目标」不是契约：允许 ±50% 偏差，但每个结局必须有落点。"""
    low = max(4, int(chapter_count * 0.5))
    high = int(chapter_count * 1.5) + 1
    if not (low <= len(chapters) <= high):
        raise PlannerError(
            f"章节数偏离太多：期望约 {chapter_count}，实际 {len(chapters)}"
        )

    used = {c["ending_key"] for c in chapters if c["ending_key"]}
    missing = ending_keys - used
    if missing:
        raise PlannerError(f"这些结局没有落点：{'、'.join(sorted(missing))}")


async def plan(brief: dict, *, chapter_count: int, attempts: int = 2) -> dict:
    """规划对格式很敏感：模型偶发不按 JSON 输出，重试一次比直接失败划算。"""
    endings = brief.get("endings") or []
    ending_keys = {str(e.get("key")) for e in endings}
    last_error = "未知错误"

    for _ in range(max(1, attempts)):
        try:
            raw = await llm.generate_text(
                build_messages(brief, chapter_count),
                max_tokens=6000,
                temperature=0.3,
                response_format={"type": "json_object"},
            )
        except llm.LLMError as exc:
            last_error = f"规划调用失败：{exc}"
            continue

        data = extract_json(raw)
        if data is None:
            last_error = "模型没有返回可解析的 JSON（可能被截断）"
            continue

        try:
            chapters = _normalize(data, ending_keys)
            appended = _ensure_endings(chapters, endings)
            validate(chapters, ending_keys, chapter_count)
        except PlannerError as exc:
            last_error = str(exc)
            continue

        return {
            "chapters": chapters,
            "chapter_count": len(chapters),
            "appended_endings": appended,
        }

    raise PlannerError(f"{last_error}（已重试 {attempts} 次）")