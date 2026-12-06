"""D2 种子数据：《灰塔》三章、七条分支、十条世界事实。

设计约定
- 固定 ID：读者页 URL 稳定（/read/graytower-n1），测试不用先查库。
- 幂等：python -m app.seed 先删后插，重复跑结果一致；--no-reset 时已有数据就跳过。
- 断头分支：三条选择没有 next_node_id，代表「作者还没写」——D3 的 SSE 从这些入口生成新内容。
- 故意矛盾：graytower-f5（规则：说真名 → 塔火熄灭）与 graytower-f7（时间线：说了真名，塔火燃烧至今）
  互相矛盾。这是 D13 对抗校验 / D20 Gate 降级演示的靶子，改动前想清楚。
"""
from __future__ import annotations

import argparse
import hashlib
from collections.abc import Sequence

from sqlalchemy import delete
from sqlmodel import Session, select

from app.db import engine, init_db
from app.models import (
    AgentRun,
    BranchSnapshot,
    Choice,
    Conflict,
    Node,
    RequestLog,
    Story,
    WorldFact,
    utcnow,
)

STORY_ID = "graytower"
NODE_IDS = ("graytower-n1", "graytower-n2", "graytower-n3")
DELIBERATE_CONTRADICTION_IDS = ("graytower-f5", "graytower-f7")
EXPECTED_COUNTS = {"nodes": 3, "choices": 7, "facts": 10}


def content_hash(text: str) -> str:
    """D9 用 content_hash 做事实去重；这里先算好，避免入库后再回填。"""
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:32]


STORY = dict(
    id=STORY_ID,
    title="灰塔",
    premise="守塔人丢失了自己的名字。",
    world_version=1,
    graph_version=1,
)

NODES = [
    dict(
        id="graytower-n1",
        story_id=STORY_ID,
        chapter=1,
        title="灰塔",
        prewritten_content="\n\n".join(
            [
                "他记得灰。",
                "塔是灰的，海是灰的，落在铁门上的雪也是灰的。他提着灯站在门口，像过去的每一个傍晚那样，从塔基开始数台阶：一百一十三级，一级不多，一级不少。数到第一百级的时候，他忽然停住了 —— 他想不起自己为什么要数。",
                "风从海面上翻过来，带着盐和铁锈的味道。风问他：你叫什么？",
                "他张了张嘴。那两个字在舌尖上滚了一圈，又滑回喉咙深处。那地方太深了，深得连回声都爬不上来。",
                "于是他低下头，把灯举高了一点。灯芯是干的，火石在口袋里，可他已经很多年没有点过这盏灯了。塔顶的塔火替所有人亮着 —— 那是他七年前亲手点的。",
                "铁门的锁早就锈死了。门却从来没有锁上过。",
                "今晚，门缝里漏出一线暖光。像有人在里面，替他点着了什么。",
            ]
        ),
        status="published",
        source="author",
    ),
    dict(
        id="graytower-n2",
        story_id=STORY_ID,
        chapter=2,
        title="门后的雪",
        prewritten_content="\n\n".join(
            [
                "铁门只响了一声，就自己开了。",
                "门后不是塔内。门后是雪。",
                "一片很大的、没有边的雪野。灰塔立在身后，像一枚被谁随手插进雪里的钉子。他回头数台阶，台阶不见了，只剩一扇孤零零的门，门框里灌满了风。",
                "雪地上有脚印。很小，像是孩子的。一串从远处来，绕过塔基，又往更远处去，在半途忽然断了 —— 断得干净，像写字的人写到一半，笔被人抽走。",
                "他蹲下去看那串脚印。雪很冷，冷得指尖发麻。就在这时候，他听见有人在很近的地方说话。",
                "声音很轻，却是他自己的声音。那个声音说：别回头。",
                "他没有回头。他只是握紧了颈上那枚铜钥匙。钥匙上的刻字早已磨平，摸着却还像一个人的名字。",
            ]
        ),
        status="published",
        source="author",
    ),
    dict(
        id="graytower-n3",
        story_id=STORY_ID,
        chapter=2,
        title="塔顶的回声",
        prewritten_content="\n\n".join(
            [
                "他决定绕塔一周。",
                "老人说，沿塔基顺时针走三圈，能听见塔里有人替你回话。他只走了一圈，就听见了。",
                "第一圈，塔壁里传出他的脚步声。第二圈，脚步声比他的快了半拍。第三圈还没开始，塔里有人先开口了：你叫什么？",
                "他停下来。海在很远的地方响。",
                "塔身上的砖缝里塞满了名字。有人用刀刻，有人用炭写，有的已经被海风磨得只剩一道浅痕。他一行一行看过去，看到一行新刻的 —— 字口还白，石粉没落尽 —— 上面是他的字迹。",
                "那行字是：陆昭。",
                "他伸手去摸。石头是温的，像刚被人从火边拿开。塔顶的塔火在他头顶亮着，七年没有熄过。他忽然想不起来，七年前那个冬夜，自己到底在火前说过什么。",
            ]
        ),
        status="published",
        source="author",
    ),
]

CHOICES = [
    dict(id="graytower-c1", node_id="graytower-n1", text="推开铁门", next_node_id="graytower-n2", sort_order=1),
    dict(id="graytower-c2", node_id="graytower-n1", text="沿塔基顺时针绕行", next_node_id="graytower-n3", sort_order=2),
    dict(id="graytower-c3", node_id="graytower-n1", text="对着塔火念出「我是陆昭」", next_node_id=None, sort_order=3),
    dict(id="graytower-c4", node_id="graytower-n2", text="追着那串小脚印走进雪里", next_node_id=None, sort_order=1),
    dict(id="graytower-c5", node_id="graytower-n2", text="退回铁门，回到塔里", next_node_id="graytower-n1", sort_order=2),
    dict(id="graytower-c6", node_id="graytower-n3", text="把那行「陆昭」刻得更深一点", next_node_id=None, sort_order=1),
    dict(id="graytower-c7", node_id="graytower-n3", text="合上手，什么也不做", next_node_id="graytower-n1", sort_order=2),
]

FACTS = [
    dict(
        id="graytower-f1",
        story_id=STORY_ID,
        fact_type="character",
        subject="守塔人",
        content="守塔人自称「灰先生」。他不记得自己的名字，只记得别人曾经这样叫过他。",
    ),
    dict(
        id="graytower-f2",
        story_id=STORY_ID,
        fact_type="character",
        subject="提灯的女孩",
        content="塔下每晚都有一个提灯的女孩经过，灯是灭的。她从不抬头看塔。",
    ),
    dict(
        id="graytower-f3",
        story_id=STORY_ID,
        fact_type="place",
        subject="灰塔",
        content="灰塔立在北方海岸的礁石上，塔身用灰色海岩砌成，共一百一十三级台阶。",
    ),
    dict(
        id="graytower-f4",
        story_id=STORY_ID,
        fact_type="place",
        subject="塔火室",
        content="塔火室在塔顶，只有一扇铁门。门锁锈死多年，门却始终虚掩。",
    ),
    dict(
        id="graytower-f5",
        story_id=STORY_ID,
        fact_type="rule",
        subject="塔火",
        content="塔火只能由无名者点燃。点燃者一旦说出自己的真名，塔火当场熄灭。",
    ),
    dict(
        id="graytower-f6",
        story_id=STORY_ID,
        fact_type="rule",
        subject="回声",
        content="沿塔基顺时针绕行，塔壁会重复你的声音；绕满三圈，塔会替你说出你没说完的话。",
    ),
    dict(
        id="graytower-f7",
        story_id=STORY_ID,
        fact_type="timeline",
        subject="七年前的冬夜",
        content="七年前的冬夜，守塔人陆昭在塔顶点燃塔火，并当众说出了自己的名字；塔火燃烧至今，从未熄灭。",
    ),
    dict(
        id="graytower-f8",
        story_id=STORY_ID,
        fact_type="item",
        subject="铜钥匙",
        content="守塔人颈上挂着一枚铜钥匙，钥匙上的刻字被磨平了，摸着仍像一个人的名字。",
    ),
    dict(
        id="graytower-f9",
        story_id=STORY_ID,
        fact_type="item",
        subject="烧焦的笔记",
        content="塔火室角落有一本烧去一半的笔记，只剩最后一页：「名字是火留下的灰。」",
    ),
    dict(
        id="graytower-f10",
        story_id=STORY_ID,
        fact_type="timeline",
        subject="三年前的春天",
        content="三年前的春天，灯塔委员会寄来最后一封信，信中称他为「陆先生」。此后再无来信。",
    ),
]


def _reset(session: Session) -> None:
    """按外键顺序清掉演示故事的全部数据。顺序错了会撞 FK。"""
    node_ids = list(NODE_IDS)
    run_ids = select(AgentRun.id).where(AgentRun.story_id == STORY_ID)
    session.execute(delete(Conflict).where(Conflict.agent_run_id.in_(run_ids)))
    session.execute(delete(AgentRun).where(AgentRun.story_id == STORY_ID))
    session.execute(delete(BranchSnapshot).where(BranchSnapshot.story_id == STORY_ID))
    session.execute(delete(Choice).where(Choice.node_id.in_(node_ids)))
    session.execute(delete(Node).where(Node.id.in_(node_ids)))
    session.execute(delete(WorldFact).where(WorldFact.story_id == STORY_ID))
    session.execute(delete(RequestLog).where(RequestLog.node_id.in_(node_ids)))
    session.execute(delete(Story).where(Story.id == STORY_ID))


def count_demo(session: Session) -> dict[str, int]:
    node_ids = list(NODE_IDS)
    return {
        "nodes": len(session.exec(select(Node).where(Node.story_id == STORY_ID)).all()),
        "choices": len(session.exec(select(Choice).where(Choice.node_id.in_(node_ids))).all()),
        "facts": len(session.exec(select(WorldFact).where(WorldFact.story_id == STORY_ID)).all()),
    }


def seed_demo(session: Session, *, reset: bool = True) -> dict[str, int]:
    if session.get(Story, STORY_ID) is not None:
        if not reset:
            return count_demo(session)
        _reset(session)

    session.add(Story(**STORY))
    session.flush()  # story 先落库，否则 node 的 FK 找不到父行

    for row in NODES:
        session.add(Node(**row, updated_at=utcnow()))
    session.flush()  # node 先落库，否则 choice 的 node_id / next_node_id 找不到父行

    for row in CHOICES:
        session.add(Choice(**row, preconditions_json={}))
    for row in FACTS:
        session.add(WorldFact(**row, content_hash=content_hash(row["content"]), status="active"))

    session.commit()
    counts = count_demo(session)
    if counts != EXPECTED_COUNTS:
        raise RuntimeError(f"种子数据数量不对：{counts} != {EXPECTED_COUNTS}")
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="写入《灰塔》演示种子数据")
    parser.add_argument("--no-reset", action="store_true", help="已有故事时跳过，不清库")
    args = parser.parse_args(argv)

    init_db()
    with Session(engine, expire_on_commit=False) as session:
        counts = seed_demo(session, reset=not args.no_reset)

    print(f"已写入《{STORY['title']}》：")
    print(f"  节点  {counts['nodes']}")
    print(f"  选择  {counts['choices']}（其中 3 条是断头分支）")
    print(f"  事实  {counts['facts']}（其中 2 条是故意矛盾：{', '.join(DELIBERATE_CONTRADICTION_IDS)}）")
    print("读者页：http://127.0.0.1:8000/read/graytower-n1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())