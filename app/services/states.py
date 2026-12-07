"""D17：状态台账的读写。"""
from __future__ import annotations

from sqlmodel import Session, select

from app.models import ChapterState


def save_state(
    session: Session, story_id: str, chapter_number: int, state: dict
) -> bool:
    if not isinstance(state, dict) or not state:
        return False

    items = state.get("items") if isinstance(state.get("items"), dict) else {}
    people = state.get("people") if isinstance(state.get("people"), dict) else {}
    actions = (
        state.get("open_actions")
        if isinstance(state.get("open_actions"), list)
        else []
    )

    row = session.get(ChapterState, (story_id, chapter_number))
    if row is None:
        row = ChapterState(story_id=story_id, chapter_number=chapter_number)

    row.time_label = str(state.get("time") or "")[:40]
    row.place = str(state.get("place") or "")[:40]
    row.items_json = {str(k)[:20]: str(v)[:40] for k, v in items.items()}
    row.people_json = {str(k)[:20]: str(v)[:40] for k, v in people.items()}
    row.open_actions_json = [str(a)[:60] for a in actions if str(a).strip()]

    session.add(row)
    session.commit()
    return True


def previous_state(
    session: Session, story_id: str, chapter_number: int
) -> ChapterState | None:
    return session.exec(
        select(ChapterState)
        .where(
            ChapterState.story_id == story_id,
            ChapterState.chapter_number < chapter_number,
        )
        .order_by(ChapterState.chapter_number.desc())
        .limit(1)
    ).first()


def state_digest(row: ChapterState) -> str:
    parts = []
    if row.time_label:
        parts.append(f"时间：{row.time_label}")
    if row.place:
        parts.append(f"地点：{row.place}")
    if row.items_json:
        parts.append(
            "物件：" + "，".join(f"{k}={v}" for k, v in row.items_json.items())
        )
    if row.people_json:
        parts.append(
            "人物：" + "，".join(f"{k}={v}" for k, v in row.people_json.items())
        )
    if row.open_actions_json:
        parts.append("未完成：" + "，".join(row.open_actions_json))
    return "；".join(parts)
