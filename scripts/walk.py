"""从第 1 章入口一路点下去，直到出现结局卡。

用法：python scripts/walk.py <story_id> [base_url]
"""
from __future__ import annotations

import os
import re
import sys

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select

from app.db import engine
from app.models import Chapter


def entry_node(story_id: str) -> str:
    with Session(engine) as session:
        chapter = session.exec(
            select(Chapter).where(Chapter.story_id == story_id, Chapter.number == 1)
        ).first()
        if chapter is None or not chapter.node_id:
            raise SystemExit("第 1 章还没有节点")
        return chapter.node_id


def main() -> int:
    story_id = sys.argv[1]
    base = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
    client = httpx.Client(base_url=base, follow_redirects=True, timeout=30)
    url = f"/read/{entry_node(story_id)}"

    for step in range(1, 200):
        resp = client.get(url)
        if resp.status_code != 200:
            print("FAIL status=", resp.status_code, "at step", step)
            return 1
        if "ending-card" in resp.text:
            title = re.search(r'ending-card__title">([^<]*)', resp.text)
            name = title.group(1).strip() if title else "?"
            print("REACHED ENDING step=", step, "title=", name.encode("unicode_escape").decode())
            return 0
        links = re.findall(r'<a class="choice" href="(/read/[^"]+)"', resp.text)
        if not links:
            print("STUCK step=", step, "no choice links")
            return 1
        url = links[0]

    print("FAIL loop limit")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
