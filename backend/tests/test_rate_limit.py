from src.config import settings
from tests.conftest import auth_headers


def test_queries_are_limited_per_user(anon_client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT", 2)
    alice = auth_headers(anon_client, "alice@example.com")
    bob = auth_headers(anon_client, "bob@example.com")

    for _ in range(2):
        assert anon_client.post("/api/query", headers=alice, json={"query": "Ciao"}).status_code == 200
    blocked = anon_client.post("/api/query", headers=alice, json={"query": "Ciao"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0

    # il limite di Alice non riguarda Bob
    assert anon_client.post("/api/query", headers=bob, json={"query": "Ciao"}).status_code == 200


def test_login_attempts_are_limited(anon_client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT", 3)
    credentials = {"email": "nessuno@example.com", "password": "password-errata"}

    for _ in range(3):
        assert anon_client.post("/api/auth/login", json=credentials).status_code == 401
    assert anon_client.post("/api/auth/login", json=credentials).status_code == 429
