from app.config import settings
from app.services import cache


def test_cache_key_contains_versions():
    key = cache.cache_key("graytower", "graytower-n1", "graytower-c3")
    assert key == (
        "story:graytower:node:graytower-n1:choice:graytower-c3"
        f":g{settings.graph_version}:p{settings.prompt_version}:m{settings.model_version}"
    )


def test_cache_get_set_clear():
    cache.clear()
    assert cache.get("k") is None
    cache.set("k", {"text": "x"})
    assert cache.get("k")["text"] == "x"
    assert cache.size() == 1
    cache.clear()
    assert cache.get("k") is None
    assert cache.size() == 0