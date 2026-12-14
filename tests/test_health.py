import asyncio

from fastapi.testclient import TestClient

from app.api.health import health
from app.main import app


def test_health_handler():
    assert asyncio.run(health()).status == "ok"


def test_health_response():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "ok"}


def test_health_rejects_post():
    with TestClient(app) as client:
        assert client.post("/health").status_code == 405
