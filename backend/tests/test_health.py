def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "version" in response.json()


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "cache_entries" in data


def test_stats(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    assert "limits" in response.json()
