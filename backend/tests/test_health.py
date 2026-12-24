from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    origin = "http://localhost:3000"
    with TestClient(app) as client:
        response = client.get("/api/v1/health", headers={"Origin": origin})

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "DataLens API",
        "version": "0.1.0",
    }
    assert response.headers["access-control-allow-origin"] == origin
