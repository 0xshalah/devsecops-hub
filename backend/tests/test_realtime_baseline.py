"""Phase R0 baseline test: proves self-hosted /api/v1/events/stream and /poll do not exist before R1."""

import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
@pytest.mark.xfail(strict=True, reason="R0 baseline: /api/v1/events/stream and /poll are not implemented until R1")
async def test_r0_baseline_self_hosted_realtime_endpoints_absent(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
        stream_res = await client.get("/api/v1/events/stream")
        poll_res = await client.get("/api/v1/events/poll?after_sequence=0")
        assert stream_res.status_code == 200
        assert poll_res.status_code == 200
