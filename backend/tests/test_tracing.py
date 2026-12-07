import asyncio
import json
import logging
import re
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import pytest

from app.core import auth as auth_mod
from app.core.config import settings
from app.core.database import get_session_factory
from app.core.metrics import record_request, reset_metrics, route_latency_summary
from app.core.ssrf import safe_request
from app.core.tracing import finish_trace, start_trace, trace_store
from app.main import app
from app.models.domain import Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


class _ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _create_second_workspace() -> str:
    ws_id = str(uuid4())

    async def _insert():
        factory = get_session_factory()
        async with factory() as db:
            db.add(Workspace(id=ws_id, name="Tenant Two", slug=f"tenant-{ws_id[:8]}", mode="team"))
            await db.commit()

    asyncio.run(_insert())
    return ws_id


def test_trace_captures_server_and_db_spans_and_log_correlation():
    trace_store.clear()
    cookies = seed_owner_session(auth_mod.auth_store)
    logger = logging.getLogger("app.access")
    handler = _ListHandler()
    logger.addHandler(handler)
    try:
        client = TestClient(app)
        resp = client.get("/api/v1/findings?q=password123", cookies=cookies)
        assert resp.status_code == 200
        tp = resp.headers.get("traceparent", "")
        m = re.fullmatch(r"00-([0-9a-f]{32})-([0-9a-f]{16})-01", tp)
        assert m, f"invalid traceparent: {tp}"
        trace_id = m.group(1)
    finally:
        logger.removeHandler(handler)

    assert len(handler.records) == 1
    assert handler.records[0].dsh["trace_id"] == trace_id

    detail = TestClient(app).get(f"/api/v1/platform/observability/traces/{trace_id}", cookies=cookies)
    assert detail.status_code == 200
    body = detail.json()
    assert body["trace_id"] == trace_id
    assert body["workspace_id"] == DEFAULT_TEST_WS_ID
    kinds = [s["kind"] for s in body["spans"]]
    assert "server" in kinds
    assert "db" in kinds

    serialized = json.dumps(body)
    assert "SELECT " not in serialized
    assert "password123" not in serialized
    assert "password" not in serialized.lower()


def test_trace_cross_tenant_isolation_returns_404():
    trace_store.clear()
    cookies_a = seed_owner_session(auth_mod.auth_store, email="owner-a@devsecops.local", workspace_id=DEFAULT_TEST_WS_ID)
    ws_b = _create_second_workspace()
    cookies_b = seed_owner_session(auth_mod.auth_store, email="owner-b@devsecops.local", workspace_id=ws_b)

    client = TestClient(app)
    resp = client.get("/api/v1/findings", cookies=cookies_a)
    assert resp.status_code == 200
    trace_id = resp.headers["traceparent"].split("-")[1]

    other_get = client.get(f"/api/v1/platform/observability/traces/{trace_id}", cookies=cookies_b)
    assert other_get.status_code == 404

    other_list = client.get("/api/v1/platform/observability/traces", cookies=cookies_b)
    assert other_list.status_code == 200
    ids = [item["trace_id"] for item in other_list.json()["items"]]
    assert trace_id not in ids


def test_incoming_traceparent_is_preserved():
    trace_store.clear()
    cookies = seed_owner_session(auth_mod.auth_store)
    incoming_trace_id = "1234567890abcdef1234567890abcdef"
    incoming_parent = "abcdef1234567890"
    client = TestClient(app)
    resp = client.get(
        "/api/v1/services",
        cookies=cookies,
        headers={"traceparent": f"00-{incoming_trace_id}-{incoming_parent}-01"},
    )
    assert resp.status_code == 200
    assert resp.headers["traceparent"].startswith(f"00-{incoming_trace_id}-")
    detail = client.get(f"/api/v1/platform/observability/traces/{incoming_trace_id}", cookies=cookies)
    assert detail.status_code == 200
    assert detail.json()["trace_id"] == incoming_trace_id


def test_sampling_zero_drops_200_but_keeps_500(monkeypatch):
    trace_store.clear()
    cookies = seed_owner_session(auth_mod.auth_store)
    previous = settings.trace_sample_rate
    settings.trace_sample_rate = 0.0
    try:
        client = TestClient(app, raise_server_exceptions=False)
        ok_resp = client.get("/api/v1/services", cookies=cookies)
        assert ok_resp.status_code == 200
        ok_tid = ok_resp.headers["traceparent"].split("-")[1]
        assert client.get(f"/api/v1/platform/observability/traces/{ok_tid}", cookies=cookies).status_code == 404

        async def _boom(*_args, **_kwargs):
            raise RuntimeError("trace 500 error")

        monkeypatch.setattr("app.routes.findings.list_findings_db", _boom)
        err_resp = client.get("/api/v1/findings", cookies=cookies)
        assert err_resp.status_code == 500
        err_tid = err_resp.headers["traceparent"].split("-")[1]
        fetched = client.get(f"/api/v1/platform/observability/traces/{err_tid}", cookies=cookies)
        assert fetched.status_code == 200
        assert fetched.json()["status"] == 500
    finally:
        settings.trace_sample_rate = previous


@pytest.mark.asyncio
async def test_http_client_span_from_safe_request_excludes_path_and_query():
    trace_store.clear()
    trace, token = start_trace(method="POST", route="/api/v1/ci/trigger", traceparent=None)
    transport = httpx.MockTransport(lambda req: httpx.Response(201, text="queued"))
    resolver = lambda _host, _port: ["93.184.216.34"]
    try:
        async with httpx.AsyncClient(transport=transport) as mock_client:
            resp = await safe_request(
                "POST",
                "https://ci.example.com/job/secret-job/buildWithParameters?token=super-secret-token",
                resolver=resolver,
                client=mock_client,
            )
            assert resp.status_code == 201
    finally:
        finish_trace(
            trace,
            token,
            workspace_id=DEFAULT_TEST_WS_ID,
            route="/api/v1/ci/trigger",
            status=200,
            duration_ms=5.0,
        )

    http_spans = [s for s in trace.spans if s.kind == "http_client"]
    assert len(http_spans) == 1
    attrs = http_spans[0].attributes
    assert attrs["net.peer.name"] == "ci.example.com"
    assert attrs["http.method"] == "POST"
    assert attrs["http.status_code"] == 201
    serialized = json.dumps(attrs)
    assert "secret-job" not in serialized
    assert "super-secret-token" not in serialized


def test_route_latency_summary_and_endpoint():
    reset_metrics()
    for d in (0.01, 0.02, 0.03, 0.04, 0.20, 0.30, 0.40, 0.45, 0.80, 0.90):
        record_request(method="GET", route="/api/v1/findings", status=200, duration_seconds=d)
    record_request(method="GET", route="/api/v1/findings", status=500, duration_seconds=0.60)

    summary = route_latency_summary()
    assert summary["window"] == "process_lifetime"
    assert summary["totals"]["total_requests"] == 11
    assert summary["totals"]["total_5xx"] == 1
    assert round(summary["totals"]["error_rate"], 4) == round(1 / 11, 4)

    routes = {r["route"]: r for r in summary["routes"]}
    f_row = routes["/api/v1/findings"]
    assert f_row["count"] == 11
    assert 100.0 <= f_row["p50_ms"] <= 500.0
    assert 500.0 <= f_row["p95_ms"] <= 1000.0

    cookies = seed_owner_session(auth_mod.auth_store)
    resp = TestClient(app).get("/api/v1/platform/observability/summary", cookies=cookies)
    assert resp.status_code == 200
    data = resp.json()
    assert data["window"] == "process_lifetime"
    assert "routes" in data and "totals" in data
