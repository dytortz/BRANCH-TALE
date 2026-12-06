"""D9：世界事实检索。Chroma 持久化 + 预计算向量（embedding_function=None）。

- 索引：ensure_index() 把故事的世界事实写进 Chroma，幂等；
- 检索：retrieve() 纯读、不碰 SQLModel Session，可安全在 async 生成器里调用；
- 兜底：调用方 catch 异常，按「无检索」继续（正式降级在 D14）。
"""
from __future__ import annotations

import sys
from dataclasses import dataclass

import chromadb
from sqlmodel import Session, select

from app.config import settings
from app.models import WorldFact
from app.services.embedding import embed, embed_many

COLLECTION = "story_facts"

_clients: dict[str, object] = {}
_indexed: set[tuple[str, str]] = set()


@dataclass(frozen=True)
class FactHit:
    id: str
    content: str
    fact_type: str
    subject: str
    score: float


def _client(path: str):
    client = _clients.get(path)
    if client is None:
        client = chromadb.PersistentClient(path=path)
        _clients[path] = client
    return client


def _collection(path: str):
    return _client(path).get_or_create_collection(
        COLLECTION,
        embedding_function=None,
        metadata={"hnsw:space": "cosine"},
    )


def _active_facts(session: Session, story_id: str) -> list[WorldFact]:
    stmt = select(WorldFact).where(
        WorldFact.story_id == story_id, WorldFact.status == "active"
    )
    return list(session.exec(stmt).all())


def ensure_index(session: Session, story_id: str, *, force: bool = False) -> int:
    """把该故事的事实写进 Chroma；条数没变就跳过。返回事实条数。"""
    path = settings.chroma_dir
    collection = _collection(path)
    facts = _active_facts(session, story_id)

    if not force and (path, story_id) in _indexed:
        return len(facts)

    existing = collection.get(where={"story_id": story_id})
    if force or len(existing["ids"]) != len(facts):
        if facts:
            collection.upsert(
                ids=[f.id for f in facts],
                embeddings=embed_many([f.content for f in facts]),
                documents=[f.content for f in facts],
                metadatas=[
                    {
                        "story_id": f.story_id,
                        "fact_type": f.fact_type,
                        "subject": f.subject,
                    }
                    for f in facts
                ],
            )
    _indexed.add((path, story_id))
    return len(facts)


def retrieve(
    story_id: str,
    query: str,
    *,
    top_k: int | None = None,
    fact_types: list[str] | None = None,
) -> list[FactHit]:
    """语义检索。不含 DB 访问，失败由调用方兜底。"""
    k = top_k or settings.rag_top_k
    where: dict = {"story_id": story_id}
    if fact_types:
        where = {
            "$and": [
                {"story_id": story_id},
                {"fact_type": {"$in": list(fact_types)}},
            ]
        }

    collection = _collection(settings.chroma_dir)
    if collection.count() == 0:
        return []

    result = collection.query(
        query_embeddings=[embed(query)],
        n_results=k,
        where=where,
    )

    hits: list[FactHit] = []
    for fid, doc, meta, dist in zip(
        result["ids"][0],
        result["documents"][0],
        result["metadatas"][0],
        result["distances"][0],
    ):
        hits.append(
            FactHit(
                id=fid,
                content=doc,
                fact_type=(meta or {}).get("fact_type", ""),
                subject=(meta or {}).get("subject", ""),
                score=1.0 - float(dist),
            )
        )
    return hits


def _rebuild() -> None:
    from app.db import engine

    client = _client(settings.chroma_dir)
    try:
        client.delete_collection(COLLECTION)
    except Exception:  # 集合本来就不存在
        pass
    _indexed.clear()

    with Session(engine) as session:
        story_ids = {f.story_id for f in session.exec(select(WorldFact)).all()}
        for story_id in sorted(story_ids):
            count = ensure_index(session, story_id, force=True)
            print(f"indexed {story_id}: {count} facts")


if __name__ == "__main__":
    if "--rebuild" in sys.argv:
        _rebuild()
    else:
        print("usage: python -m app.services.rag --rebuild")