"""修复历史数据：把共享章排到前面、结局章排到最后，然后重新接线。

用法：python scripts/repair_order.py <story_id>
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select

from app.db import engine
from app.models import BranchSnapshot, Chapter, Choice, ChoiceEffect, Node
from app.services.longform import wire_choices


def main(story_id: str) -> None:
    with Session(engine) as session:
        chapters = session.exec(
            select(Chapter).where(Chapter.story_id == story_id)
        ).all()

        ordered = sorted(chapters, key=lambda c: (bool(c.ending_key), c.number))
        for index, chapter in enumerate(ordered, start=1):
            chapter.number = index
            if chapter.node_id:
                node = session.get(Node, chapter.node_id)
                if node is not None:
                    node.chapter = index
                    session.add(node)
            session.add(chapter)
        session.commit()

        node_ids = [
            n.id
            for n in session.exec(select(Node).where(Node.story_id == story_id)).all()
        ]

        for snap in session.exec(
            select(BranchSnapshot).where(BranchSnapshot.node_id.in_(node_ids))
        ).all():
            session.delete(snap)
        session.commit()

        choices = session.exec(
            select(Choice).where(Choice.node_id.in_(node_ids))
        ).all()
        choice_ids = [c.id for c in choices]
        if choice_ids:
            for effect in session.exec(
                select(ChoiceEffect).where(ChoiceEffect.choice_id.in_(choice_ids))
            ).all():
                session.delete(effect)
            session.commit()

        for choice in choices:
            session.delete(choice)
        session.commit()

        print("renumbered=", len(ordered))
        print("wired=", wire_choices(session, story_id))


if __name__ == "__main__":
    main(sys.argv[1])
