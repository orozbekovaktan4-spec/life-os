from httpx import AsyncClient


async def test_root_health_endpoint(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == "LIFE OS"
    assert payload["dependencies"]["database"]["status"] == "ok"
    assert payload["dependencies"]["redis"]["status"] == "ok"


async def test_v1_health_endpoint(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["dependencies"]["database"]["status"] == "ok"
    assert payload["dependencies"]["redis"]["status"] == "ok"


async def test_invalid_route_returns_404(client: AsyncClient) -> None:
    response = await client.get("/api/v1/nonexistent-endpoint")
    assert response.status_code == 404
