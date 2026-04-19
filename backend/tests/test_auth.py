def register(anon_client, email="mario@example.com", password="password-sicura"):
    return anon_client.post("/api/auth/register", json={"email": email, "password": password})


def test_register_returns_token(anon_client):
    response = register(anon_client, email="  Mario@Example.com ")
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "mario@example.com"


def test_register_duplicate_email(anon_client):
    register(anon_client)
    assert register(anon_client, email="MARIO@example.com").status_code == 409


def test_register_validates_input(anon_client):
    assert register(anon_client, email="non-una-email").status_code == 422
    assert register(anon_client, password="corta").status_code == 422


def test_login_and_me(anon_client):
    register(anon_client)
    response = anon_client.post(
        "/api/auth/login", json={"email": "mario@example.com", "password": "password-sicura"}
    )
    assert response.status_code == 200
    token = response.json()["access_token"]

    me = anon_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "mario@example.com"


def test_login_wrong_password(anon_client):
    register(anon_client)
    response = anon_client.post(
        "/api/auth/login", json={"email": "mario@example.com", "password": "password-errata"}
    )
    assert response.status_code == 401


def test_login_unknown_user(anon_client):
    response = anon_client.post(
        "/api/auth/login", json={"email": "nessuno@example.com", "password": "password-sicura"}
    )
    assert response.status_code == 401


def test_oauth2_token_endpoint(anon_client):
    register(anon_client)
    response = anon_client.post(
        "/api/auth/token", data={"username": "mario@example.com", "password": "password-sicura"}
    )
    assert response.status_code == 200


def test_me_requires_valid_token(anon_client):
    assert anon_client.get("/api/auth/me").status_code == 401
    bad = anon_client.get("/api/auth/me", headers={"Authorization": "Bearer non-valido"})
    assert bad.status_code == 401


def test_expired_token_is_rejected(anon_client, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "JWT_EXPIRE_MINUTES", -1)
    token = register(anon_client).json()["access_token"]
    assert anon_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_generated_secret_is_persisted(tmp_path, monkeypatch):
    from src.config import settings
    from src.services import auth_service

    monkeypatch.setattr(settings, "JWT_SECRET", None)
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    auth_service._secret_from_file.cache_clear()
    try:
        token, _ = auth_service.create_access_token("user-1")
        assert (tmp_path / ".jwt_secret").exists()
        auth_service._secret_from_file.cache_clear()  # simula un riavvio
        assert auth_service.decode_access_token(token) == "user-1"
    finally:
        auth_service._secret_from_file.cache_clear()
