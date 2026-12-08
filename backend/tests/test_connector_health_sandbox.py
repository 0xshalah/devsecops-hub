"""N4 tests: Sandbox connector (zero external HTTP), connector health SLO + metrics, and per-provider rate limits."""

from uuid import uuid4

import httpx
import pytest

from app.connectors.registry import build_provider_adapter
from app.core.config import settings
from app.core.rate_limit import api_rate_limiter
from app.main import app


@pytest.mark.asyncio
async def test_sandbox_connector_never_makes_external_http_calls(monkeypatch):
    async def _forbid_network(*_args, **_kwargs):
        raise AssertionError("Sandbox connector must never make external HTTP requests")

    monkeypatch.setattr(httpx.AsyncClient, "request", _forbid_network)
    adapter = build_provider_adapter("sandbox", {"display_name": "Local Sandbox"})
    assert adapter.contract_version == "v1"

    conn_res = await adapter.test_connection()
    assert conn_res["status"] == "healthy"
    assert conn_res["sandbox"] is True

    assets = await adapter.discover_assets()
    assert len(assets) >= 1

    trig = await adapter.trigger_run(ref="main")
    assert trig["status"] == "queued"
    assert trig["provider"] == "sandbox"

    runs = await adapter.sync_runs(limit=3)
    assert len(runs) >= 1


@pytest.mark.asyncio
async def test_connector_health_slo_metrics_and_per_provider_rate_limit(owner_cookies, monkeypatch):
    api_rate_limiter.reset()
    transport = httpx.ASGITransport(app=app)
    orig_provider_limit = getattr(settings, "provider_rate_limit_requests", 120)
    orig_metrics_token = settings.metrics_token
    settings.metrics_token = ""
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
            created = await client.post(
                "/api/v1/connectors",
                json={
                    "provider": "sandbox",
                    "name": f"Sandbox CI {uuid4().hex[:6]}",
                    "base_url": "https://sandbox.internal.local",
                    "api_token": "sandbox-local-token",
                },
            )
            assert created.status_code == 201, created.text
            conn_id = created.json()["id"]

            # Test health on sandbox connector (must mark healthy locally)
            health_res = await client.post(f"/api/v1/connectors/{conn_id}/test")
            assert health_res.status_code == 200, health_res.text
            assert health_res.json()["health_status"] == "healthy"

            # Check health SLO endpoint
            slo = await client.get("/api/v1/connectors/health-slo")
            assert slo.status_code == 200, slo.text
            slo_body = slo.json()
            assert slo_body["slo_target"] == pytest.approx(0.99)
            by_provider = {item["provider"]: item for item in slo_body["providers"]}
            assert "sandbox" in by_provider
            assert by_provider["sandbox"]["total_connectors"] >= 1
            assert by_provider["sandbox"]["healthy_connectors"] >= 1
            assert by_provider["sandbox"]["health_slo_ratio"] == pytest.approx(1.0)
            assert by_provider["sandbox"]["slo_met"] is True

            # Verify Prometheus gauge exported
            metrics_resp = await client.get("/metrics")
            assert metrics_resp.status_code == 200
            assert 'connector_health_slo_ratio{provider="sandbox"}' in metrics_resp.text

            # Verify per-provider rate limit: burst on sandbox returns 429 without starving another provider
            api_rate_limiter.reset()
            monkeypatch.setattr(settings, "provider_rate_limit_requests", 2, raising=False)
            for _ in range(2):
                ok = await client.post(f"/api/v1/connectors/{conn_id}/test")
                assert ok.status_code == 200, ok.text
            throttled = await client.post(f"/api/v1/connectors/{conn_id}/test")
            assert throttled.status_code == 429, throttled.text
            assert int(throttled.headers.get("retry-after", "0")) >= 1

            # Another provider bucket (e.g., sarif probe) is NOT affected by sandbox's burst
            other_created = await client.post(
                "/api/v1/connectors",
                json={
                    "provider": "sarif",
                    "name": f"SARIF Push {uuid4().hex[:6]}",
                    "base_url": "https://ci.example.com",
                    "api_token": "tok",
                },
            )
            assert other_created.status_code == 201
            other_id = other_created.json()["id"]
            other_test = await client.post(f"/api/v1/connectors/{other_id}/test")
            assert other_test.status_code != 429
    finally:
        settings.metrics_token = orig_metrics_token
        if hasattr(settings, "provider_rate_limit_requests"):
            settings.provider_rate_limit_requests = orig_provider_limit
        api_rate_limiter.reset()
