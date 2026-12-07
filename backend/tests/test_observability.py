from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.metrics import reset_metrics
from app.main import app

client = TestClient(app)
ROOT_DIR = Path(__file__).resolve().parents[2]


def test_metrics_endpoint_exposes_request_and_db_series():
    reset_metrics()
    health = client.get("/health")
    assert health.status_code == 200

    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "# TYPE http_requests_total counter" in body
    assert 'http_requests_total{method="GET",route="/health",status="200"} 1' in body
    assert "# TYPE db_up gauge" in body
    assert "db_up 1" in body


def test_status_endpoint_reports_maintenance_and_components():
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["components"]["database"] == "up"
    assert body["maintenance"] is False

    previous = settings.maintenance_mode
    settings.maintenance_mode = True
    try:
        blocked = client.post("/api/v1/views", json={"name": "x", "scope": "findings"})
        assert blocked.status_code == 503
        assert blocked.headers["retry-after"] == "60"
        assert client.get("/api/v1/status").status_code == 200
    finally:
        settings.maintenance_mode = previous


def test_metrics_endpoint_honours_bearer_token():
    reset_metrics()
    previous = settings.metrics_token
    settings.metrics_token = "test-metrics-token"
    try:
        denied = client.get("/metrics")
        assert denied.status_code == 401

        allowed = client.get(
            "/metrics", headers={"Authorization": "Bearer test-metrics-token"}
        )
        assert allowed.status_code == 200
    finally:
        settings.metrics_token = previous


def test_maintenance_mode_allows_ingest_and_cron_and_reports_status():
    previous = settings.maintenance_mode
    settings.maintenance_mode = True
    try:
        status = client.get("/api/v1/status")
        assert status.status_code == 200
        assert status.json()["maintenance"] is True

        ingest = client.post("/api/v1/ingest/sarif", json={})
        assert ingest.status_code != 503

        cron = client.get("/api/v1/cron/retention")
        assert cron.status_code != 503
    finally:
        settings.maintenance_mode = previous


def test_game_day_runbook_and_script_safety():
    script = ROOT_DIR / "scripts" / "game_day.sh"
    runbook = ROOT_DIR / "docs" / "runbooks" / "game-day.md"
    template = ROOT_DIR / "docs" / "runbooks" / "postmortem-template.md"
    assert script.is_file()
    assert runbook.is_file()
    assert template.is_file()
    body = script.read_text(encoding="utf-8")
    assert "docker rm" not in body
    assert "down -v" not in body
    assert "trap " in body and "docker start" in body
