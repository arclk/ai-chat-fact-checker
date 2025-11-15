import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.main import app
from src.services.llm import get_llm


@pytest.fixture(autouse=True)
def mock_llm(monkeypatch):
    # I test non devono mai chiamare API esterne
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    get_llm.cache_clear()
    yield
    get_llm.cache_clear()


@pytest.fixture(autouse=True)
def tmp_upload_dir(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    return upload_dir


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
