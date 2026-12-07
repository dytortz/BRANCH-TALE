"""D16：事实与伏笔的落库。

事实去重靠 content_hash（与 seed 一致：sha256 前 32 位）；
伏笔用 key 去重，状态 open → paid。
"""
from __future__ import annotations

import hashlib

from sqlmodel import Session, select

from app.models import Foreshadow, WorldFact

FACT_TYPES = {"character", "place", "rule", "timeline", "item"}


def content_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:32]


def save_facts(
    session: Session, story_id: str, facts: list[dict], *, chapter_number: int = 0
) -> int:
    created = 0
    for item in facts or []:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if len(content) < 6:
            continue
        fact_type = str(item.get("fact_type") or "rule")
        if fact_type not in FACT_TYPES:
            fact_type = "rule"
        digest = content_hash(content)
        exists = session.exec(
            select(WorldFact).where(
                WorldFact.story_id == story_id, WorldFact.content_hash == digest
            )
        ).first()
        if exists is not None:
            continue
        session.add(
            WorldFact(
                story_id=story_id,
                fact_type=fact_type,
                subject=str(item.get("subject") or "")[:40],
                content=content,
                content_hash=digest,
                version=1,
                status="active",
            )
        )
        created += 1
    if created:
        session.commit()
    return created


def open_foreshadows(
    session: Session, story_id: str, limit: int = 10
) -> list[Foreshadow]:
    return list(
        session.exec(
            select(Foreshadow)
            .where(Foreshadow.story_id == story_id, Foreshadow.status == "open")
            .order_by(Foreshadow.created_at)
            .limit(limit)
        ).all()
    )


def save_foreshadows(
    session: Session, story_id: str, chapter_number: int, items: list[dict]
) -> int:
    created = 0
    for item in items or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        note = str(item.get("note") or "").strip()
        if not key or not note:
            continue
        exists = session.exec(
            select(Foreshadow).where(
                Foreshadow.story_id == story_id, Foreshadow.key == key
            )
        ).first()
        if exists is not None:
            continue
        session.add(
            Foreshadow(
                story_id=story_id,
                key=key,
                note=note,
                chapter_number=chapter_number,
                planned_payoff=str(item.get("planned_payoff") or ""),
            )
        )
        created += 1
    if created:
        session.commit()
    return created


def mark_paid(session: Session, story_id: str, keys: list[str]) -> int:
    marked = 0
    for key in keys or []:
        row = session.exec(
            select(Foreshadow).where(
                Foreshadow.story_id == story_id, Foreshadow.key == str(key)
            )
        ).first()
        if row is not None and row.status != "paid":
            row.status = "paid"
            session.add(row)
            marked += 1
    if marked:
        session.commit()
    return marked
