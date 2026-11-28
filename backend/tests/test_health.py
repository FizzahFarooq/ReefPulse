def test_health_endpoint_responds(client):
    resp = client.get("/api/health")
    assert resp.status_code in (200, 503)
    body = resp.get_json()
    assert set(body["services"]) == {"database", "redis", "storage"}
    assert body["services"]["database"] == "ok"  # in-memory SQLite in tests
