"""D10.5：长篇流水线 CLI。

用法：
  python -m app.cli plan --input brief.json --chapters 40
  python -m app.cli plan --input brief.json --chapters 40 --dry-run
  python -m app.cli show --story <story_id>
  python -m app.cli write --story <story_id> --chapters 1-3 [--words 4000] [--force]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlmodel import Session

from app.db import engine, init_db
from app.services import evaluation, longform, metering


def _load_brief(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _parse_range(value: str) -> list[int]:
    if "-" in value:
        start, end = value.split("-", 1)
        return list(range(int(start), int(end) + 1))
    return [int(value)]


def cmd_plan(args: argparse.Namespace) -> int:
    brief = _load_brief(args.input)
    try:
        plan = asyncio.run(longform.plan_story(brief, chapter_count=args.chapters))
    except longform.LongformError as exc:
        print(f"简报不合法：{exc}")
        return 1

    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    init_db()
    with Session(engine) as session:
        story = longform.save_plan(session, brief, plan)
    print(f"story={story.id}")
    print(f"chapters={plan['chapter_count']}")
    print(f"endings={len(brief.get('endings') or [])}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    init_db()
    with Session(engine) as session:
        data = longform.story_plan(session, args.story)
    if data is None:
        print("没有这部作品")
        return 1
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def cmd_write(args: argparse.Namespace) -> int:
    init_db()
    numbers = _parse_range(args.chapters)
    with Session(engine) as session:
        for number in numbers:
            try:
                result = asyncio.run(
                    longform.write_chapter(
                        session,
                        args.story,
                        number,
                        target_words=args.words,
                        force=args.force,
                    )
                )
            except longform.LongformError as exc:
                print(f"第 {number} 章跳过：{exc}")
                continue

            if result.node is None:
                print(f"第 {number} 章被 Gate 拦下：{result.reason}")
                continue

            print(
                f"第 {number} 章写入 node={result.node.id[:8]} "
                f"chars={len(result.node.prewritten_content)} "
                f"gate={result.gate} scores={result.scores}"
            )
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    init_db()
    with Session(engine) as session:
        data = asyncio.run(
            evaluation.evaluate_story(
                session, args.story, judge_chapters=args.judge
            )
        )

    out = Path(args.out or f"reports/eval-{args.story[:8]}.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(evaluation.render_report(data), encoding="utf-8")

    print(json.dumps(data, ensure_ascii=False, indent=2))
    print(f"report={out}")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    init_db()
    with Session(engine) as session:
        data = metering.story_stats(session, args.story)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    init_db()
    with Session(engine) as session:
        totals = asyncio.run(
            longform.extract_story(session, args.story, force=args.force)
        )
    print(json.dumps(totals, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    plan_parser = sub.add_parser("plan", help="生成作品大纲")
    plan_parser.add_argument("--input", required=True, help="brief.json 路径")
    plan_parser.add_argument("--chapters", type=int, default=40)
    plan_parser.add_argument("--dry-run", action="store_true")
    plan_parser.set_defaults(func=cmd_plan)

    show_parser = sub.add_parser("show", help="打印已保存的大纲")
    show_parser.add_argument("--story", required=True)
    show_parser.set_defaults(func=cmd_show)

    write_parser = sub.add_parser("write", help="按章生成草稿")
    write_parser.add_argument("--story", required=True)
    write_parser.add_argument("--chapters", default="1", help="如 1 或 1-3")
    write_parser.add_argument("--words", type=int, default=4000)
    write_parser.add_argument("--force", action="store_true")
    write_parser.set_defaults(func=cmd_write)

    eval_parser = sub.add_parser("eval", help="评测一部作品")
    eval_parser.add_argument("--story", required=True)
    eval_parser.add_argument("--judge", action="store_true", help="跑一致性 judge（慢/贵）")
    eval_parser.add_argument("--out", default="")
    eval_parser.set_defaults(func=cmd_eval)

    stats_parser = sub.add_parser("stats", help="写作计量与成本估算")
    stats_parser.add_argument("--story", required=True)
    stats_parser.set_defaults(func=cmd_stats)

    extract_parser = sub.add_parser("extract", help="给已写章节补抽取事实/伏笔")
    extract_parser.add_argument("--story", required=True)
    extract_parser.add_argument("--force", action="store_true")
    extract_parser.set_defaults(func=cmd_extract)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
