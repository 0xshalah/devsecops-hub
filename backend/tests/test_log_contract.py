import json
import logging
import re
import sqlite3

from fastapi.testclient import TestClient
from sqlalchemy.pool import QueuePool

from app.core import auth as auth_mod
from app.core.config import settings
from app.core.metrics import record_pool_gauges, render_metrics, reset_metrics
from app.core.request_context import JsonLogFormatter
from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _capture_access_logs():
    logger = logging.getLogger("app.access")
    handler = _ListHandler()
    logger.addHandler(handler)
    return logger, handler


def test_access_log_contract_authenticated_and_redacted():
    reset_metrics()
    cookies = seed_owner_session(auth_mod.auth_store)
    token_value = next(iter(cookies.values()))
    logger, handler = _capture_access_logs()
    try:
        client = TestClient(app)
        resp = client.get(
            "/api/v1/services?token=supersecret-q",
            cookies=cookies,
            headers={"X-Request-ID": "test-req-1"},
        )
        assert resp.status_code == 200
        assert resp.headers.get("x-request-id") == "test-req-1"

        denied = client.get(
            "/api/v1/services",
            headers={"X-Request-ID": "test-req-2", "Authorization": "Bearer secret-bearer-val"},
        )
        assert denied.status_code == 401
    finally:
        logger.removeHandler(handler)

    assert len(handler.records) == 2
    rec = handler.records[0]
    payload = getattr(rec, "dsh", {})
    assert payload["request_id"] == "test-req-1"
    assert payload["route"] == "/api/v1/services"
    assert payload["status"] == 200
    assert payload["workspace_id"] == DEFAULT_TEST_WS_ID
    assert payload["actor_type"] == "human"
    assert payload["duration_ms"] >= 0

    formatted = JsonLogFormatter().format(rec)
    parsed = json.loads(formatted)
    assert parsed["request_id"] == "test-req-1"
    assert token_value not in formatted
    assert "supersecret-q" not in formatted

    denied_formatted = JsonLogFormatter().format(handler.records[1])
    assert "secret-bearer-val" not in denied_formatted
    assert "Bearer" not in denied_formatted

    metrics_text = TestClient(app).get("/metrics").text
    assert 'http_request_duration_seconds_bucket{method="GET",route="/api/v1/services"' in metrics_text
    assert "http_requests_in_flight" in metrics_text


def test_access_log_anonymous_and_invalid_request_id():
    reset_metrics()
    logger, handler = _capture_access_logs()
    try:
        client = TestClient(app)
        resp = client.get("/health", headers={"X-Request-ID": "bad id"})
        assert resp.status_code == 200
        req_id = resp.headers.get("x-request-id", "")
        assert re.fullmatch(r"[0-9a-f]{32}", req_id)
    finally:
        logger.removeHandler(handler)

    assert len(handler.records) == 1
    payload = handler.records[0].dsh
    assert payload["actor_type"] == "anonymous"
    assert payload["workspace_id"] is None
    assert payload["request_id"] == req_id


def test_access_log_excludes_sarif_body():
    reset_metrics()
    cookies = seed_owner_session(auth_mod.auth_store)
    logger, handler = _capture_access_logs()
    sarif = {
        "runs": [
            {
                "tool": {"driver": {"name": "Semgrep", "rules": []}},
                "results": [
                    {
                        "ruleId": "python.audit.test",
                        "level": "warning",
                        "message": {"text": "SARIF-BODY-MARKER should never appear in logs"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "app.py"},
                                    "region": {"startLine": 1},
                                }
                            }
                        ],
                    }
                ],
            }
        ]
    }
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/ingest/sarif",
            cookies=cookies,
            json={"service_name": "svc-log-test", "sarif": sarif},
        )
        assert resp.status_code == 200
    finally:
        logger.removeHandler(handler)

    assert len(handler.records) == 1
    formatted = JsonLogFormatter().format(handler.records[0])
    assert "SARIF-BODY-MARKER" not in formatted


def test_forced_500_logs_and_records_metrics(monkeypatch):
    reset_metrics()
    cookies = seed_owner_session(auth_mod.auth_store)

    async def _boom(*_args, **_kwargs):
        raise RuntimeError("forced test error")

    monkeypatch.setattr("app.routes.findings.list_findings_db", _boom)
    logger, handler = _capture_access_logs()
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/api/v1/findings", cookies=cookies)
        assert resp.status_code == 500
        req_id = resp.headers.get("x-request-id")
        assert req_id
        assert resp.json()["request_id"] == req_id
    finally:
        logger.removeHandler(handler)

    assert len(handler.records) == 1
    payload = handler.records[0].dsh
    assert payload["status"] == 500
    assert payload["request_id"] == req_id

    metrics_text = TestClient(app).get("/metrics").text
    assert 'http_requests_total{method="GET",route="/api/v1/findings",status="500"} 1' in metrics_text


def test_maintenance_503_logged_with_request_id():
    reset_metrics()
    logger, handler = _capture_access_logs()
    previous = settings.maintenance_mode
    settings.maintenance_mode = True
    try:
        client = TestClient(app)
        resp = client.post("/api/v1/views", json={"name": "x", "scope": "findings"})
        assert resp.status_code == 503
        req_id = resp.headers.get("x-request-id")
        assert req_id
        assert resp.json()["request_id"] == req_id
    finally:
        settings.maintenance_mode = previous
        logger.removeHandler(handler)

    assert len(handler.records) == 1
    payload = handler.records[0].dsh
    assert payload["status"] == 503
    assert payload["request_id"] == req_id


def test_record_pool_gauges_emits_queuepool_metrics():
    reset_metrics()
    pool = QueuePool(lambda: sqlite3.connect(":memory:"), pool_size=3)
    try:
        record_pool_gauges(pool)
        rendered = render_metrics()
        assert 'db_pool_connections{state="size"} 3.0' in rendered
        assert 'db_pool_connections{state="checkedout"} 0.0' in rendered
        assert 'db_pool_connections{state="available"} 3.0' in rendered
    finally:
        pool.dispose()
