import pytest
from fastapi.testclient import TestClient

from src.config import settings
from src.main import app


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
