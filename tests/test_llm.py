import asyncio
import json

import httpx
import pytest

from app.config import settings
from app.services import llm, prompt


def test_build_messages_contains_context():
    msgs = prompt.build_messages(
        premise="守塔人丢失了自己的名字。",
        node_title="灰塔",
        node_tail="他记得灰。",
        choice_text="推开铁门",
    )
    assert msgs[0]["role"] == "system"
    assert msgs[1]["role"] == "user"
    assert "推开铁门" in msgs[1]["content"]
    assert "灰塔" in msgs[1]["content"]
    assert "他记得灰。" in msgs[1]["content"]


def test_generate_text_parses_openai_response(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "  他推开门。 "}}]},
        )

    text = asyncio.run(
        llm.generate_text(
            [{"role": "user", "content": "续写"}],
            transport=httpx.MockTransport(handler),
        )
    )
    assert text == "他推开门。"
    assert seen["auth"] == "Bearer test-key"
    assert seen["url"].endswith("/chat/completions")
    assert seen["body"]["model"] == settings.llm_model


def test_generate_text_raises_on_http_error(monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    transport = httpx.MockTransport(lambda request: httpx.Response(500, text="boom"))
    with pytest.raises(llm.LLMError):
        asyncio.run(
            llm.generate_text([{"role": "user", "content": "x"}], transport=transport)
        )

def test_build_messages_includes_facts():
    msgs = prompt.build_messages(
        premise="守塔人丢失了自己的名字。",
        node_title="灰塔",
        node_tail="他记得灰。",
        choice_text="推开铁门",
        facts=["塔火只能由无名者点燃。"],
    )
    assert "相关世界设定" in msgs[1]["content"]
    assert "塔火只能由无名者点燃。" in msgs[1]["content"]