import asyncio

from app.agents import base, character, plot
from app.services import llm


def test_extract_json_handles_code_fence():
    raw = '```json\n{"title": "门后", "text": "雪落下来。"}\n```'
    assert base.extract_json(raw) == {"title": "门后", "text": "雪落下来。"}


def test_plot_parses_json(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return '{"title": "门后", "text": "雪落下来。", "conflicts": []}'

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        plot.run(
            {
                "premise": "守塔人丢失名字。",
                "node_title": "灰塔",
                "node_tail": "他记得灰。",
                "choice_text": "推开铁门",
                "facts": ["塔火只能由无名者点燃。"],
                "characters": {},
            }
        )
    )
    assert result.status == "ok"
    assert result.output["title"] == "门后"
    assert result.output["text"] == "雪落下来。"
    assert result.output["conflicts"] == []


def test_plot_falls_back_to_raw_text(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return "雪落下来。"

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        plot.run(
            {
                "premise": "p",
                "node_title": "灰塔",
                "node_tail": "t",
                "choice_text": "推门",
                "facts": [],
                "characters": {},
            }
        )
    )
    assert result.status == "ok"
    assert result.output["text"] == "雪落下来。"
    assert result.output["title"].startswith("AI 草稿")


def test_character_parses_deltas(monkeypatch):
    async def fake_generate(messages, **kwargs):
        return (
            '{"characters": {"守塔人": {"memory": "松动"}}, '
            '"deltas": [{"character": "守塔人", "field": "memory", '
            '"from": "残缺", "to": "松动"}], "conflicts": []}'
        )

    monkeypatch.setattr(llm, "generate_text", fake_generate)
    result = asyncio.run(
        character.run(
            {
                "premise": "p",
                "node_title": "灰塔",
                "node_tail": "t",
                "choice_text": "推门",
                "facts": [],
                "characters": {"守塔人": {"memory": "残缺"}},
            }
        )
    )
    assert result.status == "ok"
    assert result.output["characters"]["守塔人"]["memory"] == "松动"
    assert result.output["deltas"][0]["to"] == "松动"