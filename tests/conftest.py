import pytest

from app.config import settings


@pytest.fixture(autouse=True)
def isolated_chroma(monkeypatch, tmp_path):
    """每个测试一个临时 Chroma 目录，避免污染仓库、也避免测试互相命中缓存。"""
    monkeypatch.setattr(settings, "chroma_dir", str(tmp_path / "chroma"))
