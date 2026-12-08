"""P4 tests: per-tenant/per-token rate limiting, backpressure, health immunity, and capacity docs."""

from pathlib import Path
import httpx
import pytest

from app.core import auth as auth_mod
from app.core.config import settings
from app.core.database import get_session_factory
from app.core.rate_limit import api_rate_limiter
from app.core import request_context as req_ctx_mod
from app.main import app
from app.models.domain import Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session

ROOT_DIR = Path(__file__).resolve().parents[2]


@pytest.mark.asyncio
async def test_tenant_burst_returns_429_while_health_and_other_tenant_stay_200(owner_cookies):
    api_rate_limiter.reset()
    other_ws_id = "33333333-3333-4333-8333-333333333333"
    factory = get_session_factory()
    async with factory() as db:
        db.add(Workspace(id=other_ws_id, name="Tenant B", slug="tenant-b-rl", mode="personal"))
        await db.commit()
    other_cookies = seed_owner_session(
        auth_mod.auth_store, email="tenantb@devsecops.local", workspace_id=other_ws_id, role="owner"
    )

    prev_limit = settings.tenant_rate_limit_requests
    prev_win = settings.api_rate_limit_window_seconds
    settings.tenant_rate_limit_requests = 4
    settings.api_rate_limit_window_seconds = 60
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            statuses: list[int] = []
            last_429 = None
            for _ in range(7):
                r = await client.get("/api/v1/services", cookies=owner_cookies)
                statuses.append(r.status_code)
                if r.status_code == 429:
                    last_429 = r
            assert statuses[:4] == [200, 200, 200, 200]
            assert 429 in statuses[4:]
            assert last_429 is not None
            assert int(last_429.headers["retry-after"]) >= 1
            assert last_429.headers.get("x-ratelimit-remaining") == "0"

            # Health endpoints and metrics remain 200 under burst
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/api/v1/health/live")).status_code == 200
            assert (await client.get("/api/v1/health/ready")).status_code == 200
            assert (await client.get("/api/v1/status")).status_code == 200
            metrics = await client.get("/metrics")
            assert metrics.status_code == 200
            assert 'rate_limit_rejections_total{scope="tenant"}' in metrics.text

            # Second tenant is completely unaffected
            other_resp = await client.get("/api/v1/services", cookies=other_cookies)
            assert other_resp.status_code == 200
    finally:
        settings.tenant_rate_limit_requests = prev_limit
        settings.api_rate_limit_window_seconds = prev_win
        api_rate_limiter.reset()


@pytest.mark.asyncio
async def test_per_token_rate_limit_throttles_token_independently(owner_cookies):
    api_rate_limiter.reset()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        tok_resp = await client.post(
            "/api/v1/mcp-tokens",
            json={"name": "burst-token", "scopes": ["mcp:read"], "expires_in_days": 7},
        )
        assert tok_resp.status_code == 201, tok_resp.text
        raw_token = tok_resp.json()["token"]

    prev_tenant = settings.tenant_rate_limit_requests
    prev_token = settings.token_rate_limit_requests
    settings.tenant_rate_limit_requests = 50
    settings.token_rate_limit_requests = 3
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"Authorization": f"Bearer {raw_token}"}
            codes = [(await client.get("/api/v1/findings", headers=headers)).status_code for _ in range(5)]
            assert codes[:3] == [200, 200, 200]
            assert codes[3:] == [429, 429]

            # Human owner in same workspace is still allowed under tenant limit
            assert (await client.get("/api/v1/findings", cookies=owner_cookies)).status_code == 200
            metrics = await client.get("/metrics")
            assert 'rate_limit_rejections_total{scope="token"}' in metrics.text
    finally:
        settings.tenant_rate_limit_requests = prev_tenant
        settings.token_rate_limit_requests = prev_token
        api_rate_limiter.reset()


@pytest.mark.asyncio
async def test_backpressure_rejects_excess_concurrency_but_keeps_health_200(owner_cookies):
    prev_max = settings.max_in_flight_requests
    settings.max_in_flight_requests = 1
    req_ctx_mod.set_in_flight_for_test(1)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            rejected = await client.get("/api/v1/services", cookies=owner_cookies)
            assert rejected.status_code == 503
            assert rejected.headers.get("retry-after") == "5"
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/api/v1/health/ready")).status_code == 200
            metrics = await client.get("/metrics")
            assert metrics.status_code == 200
            assert 'rate_limit_rejections_total{scope="backpressure"}' in metrics.text
    finally:
        req_ctx_mod.set_in_flight_for_test(0)
        settings.max_in_flight_requests = prev_max


def test_capacity_and_cost_per_1k_findings_documented():
    doc = (ROOT_DIR / "docs" / "runbooks" / "performance.md").read_text(encoding="utf-8")
    assert "Capacity & Cost Model" in doc
    assert "Cost per 1,000 findings" in doc
    assert "100,000 findings" in doc
    assert "429" in doc
