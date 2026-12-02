from fastapi.testclient import TestClient

from config import settings
from main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "healthy",
        "service": "ml-engine",
        "version": "0.3.0",
        "phase": 3,
    }


def test_config_loaded() -> None:
    assert settings.h3_resolution == 8
    assert settings.simulation_seed == 42
    assert settings.geo_min_lat < settings.geo_center_lat < settings.geo_max_lat
    assert settings.geo_min_lng < settings.geo_center_lng < settings.geo_max_lng
