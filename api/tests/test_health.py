async def test_health_returns_ok(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_routes_also_answer_under_the_live_sites_prefix(client):
    assert (await client.get("/api/health")).json() == {"status": "ok"}
    assert (await client.get("/api/me")).status_code == 401
    assert (await client.get("/apihealth")).status_code == 404
