"""
API Route integration tests using FastAPI TestClient.
"""

from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_health_check_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["data"]["status"] == "healthy"
    assert "version" in data["data"]
    assert "vector_db" in data["data"]
    assert "cache" in data["data"]


def test_home_page_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
