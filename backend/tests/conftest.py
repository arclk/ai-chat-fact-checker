import pytest
from fastapi.testclient import TestClient

from src import database
from src.config import settings
from src.main import app
from src.services.embeddings import get_embedder
from src.services.llm import get_llm
from src.services.llm.mock import MockProvider


@pytest.fixture(autouse=True)
def mock_llm(monkeypatch):
    # I test non devono mai chiamare API esterne né scaricare modelli
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "hash")
    monkeypatch.setattr(settings, "REINDEX_ON_STARTUP", False)
    monkeypatch.setattr(MockProvider, "delay", 0)
    # i documenti dei test sono minuscoli: senza questo verrebbero sempre passati interi
    # al modello e i test non verificherebbero la scelta degli estratti
    monkeypatch.setattr(settings, "RETRIEVAL_FULL_CONTEXT_CHARS", 0)
    get_llm.cache_clear()
    get_embedder.cache_clear()
    yield
    get_llm.cache_clear()
    get_embedder.cache_clear()


@pytest.fixture(autouse=True)
def tmp_upload_dir(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", upload_dir)
    return upload_dir


@pytest.fixture(autouse=True)
def test_secret(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", "test-secret-" + "x" * 40)
    monkeypatch.setattr(settings, "BCRYPT_ROUNDS", 4)  # hashing veloce nei test


@pytest.fixture(autouse=True)
def tmp_database(tmp_path):
    # Database SQLite isolato per ogni test
    database.configure(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    yield


@pytest.fixture(autouse=True)
def reset_rate_limits():
    from src.dependencies import auth_limiter, query_limiter

    query_limiter.reset()
    auth_limiter.reset()


@pytest.fixture
def anon_client():
    with TestClient(app) as c:
        yield c


def auth_headers(client: TestClient, email: str, password: str = "password-di-test") -> dict:
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def client(anon_client):
    """Client autenticato con un utente di test"""
    anon_client.headers.update(auth_headers(anon_client, "tester@example.com"))
    return anon_client
