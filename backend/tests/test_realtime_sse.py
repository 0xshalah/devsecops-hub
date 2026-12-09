"""Phase R1 tests: SSE /api/v1/events/stream ready, live delivery, heartbeat, query token & MCP rejection, 429 limit."""

import asyncio
import json
import httpx
import pytest

from app.core.config import settings
from app.main import app
from app.services.realtime_hub import realtime_hub
from app.services.realtime_service import emit_realtime_event
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, seed_workspace


def _parse_sse_frames(text: str) -> list[dict]:
    frames: list[dict] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        frame: dict = {}
        for line in block.splitlines():
            if line.startswith("event:"):
                frame["event"] = line.split(":", 1)[1].strip()
            elif line.startswith("id:"):
                frame["id"] = line.split(":", 1)[1].strip()
            elif line.startswith("retry:"):
                frame["retry"] = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                frame["data"] = json.loads(line.split(":", 1)[1].strip())
        if frame:
            frames.append(frame)
    return frames


@pytest.mark.asyncio
async def test_sse_stream_ready_live_event_and_heartbeat(owner_cookies, monkeypatch):
    realtime_hub.reset_for_tests()
    monkeypatch.setattr(settings, "realtime_heartbeat_seconds", 0.05)

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await session.commit()

    async def publish_soon():
        await asyncio.sleep(0.25)
        async with db() as session:
            await emit_realtime_event(
                session,
                workspace_id=DEFAULT_TEST_WS_ID,
                event_type="service.created",
                resource_type="service",
                resource_id="svc-sse-1",
                payload={"id": "svc-sse-1", "name": "billing-api"},
            )
            await session.commit()

    pub_task = asyncio.create_task(publish_soon())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
        res = await client.get("/api/v1/events/stream?max_events=1")
    await pub_task

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.headers.get("x-accel-buffering") == "no"
    frames = _parse_sse_frames(res.text)
    events = [f.get("event") for f in frames]
    assert events[0] == "ready"
    assert frames[0]["retry"] == "3000"
    assert frames[0]["data"]["status"] == "live"
    assert "heartbeat" in events
    assert "service.created" in events
    svc_frame = next(f for f in frames if f.get("event") == "service.created")
    assert svc_frame["data"]["resource_id"] == "svc-sse-1"
    assert int(svc_frame["id"]) == svc_frame["data"]["sequence"]


@pytest.mark.asyncio
async def test_sse_rejects_query_token_mcp_token_and_enforces_429(owner_cookies, monkeypatch):
    realtime_hub.reset_for_tests()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
        q_bad = await client.get("/api/v1/events/stream?token=secret-in-url")
        assert q_bad.status_code == 400

        # MCP token rejected with 403
        tok_res = await client.post(
            "/api/v1/mcp-tokens",
            json={"name": "rt-mcp", "scopes": ["mcp:read"]},
        )
        assert tok_res.status_code == 201
        raw_tok = tok_res.json()["token"]

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {raw_tok}"},
    ) as mcp_client:
        mcp_res = await mcp_client.get("/api/v1/events/stream")
        assert mcp_res.status_code == 403

    # Enforce per-workspace 429 connection limit
    monkeypatch.setattr(settings, "realtime_max_sse_per_workspace", 1)
    held = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "other-user")
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
            limited = await client.get("/api/v1/events/stream")
            assert limited.status_code == 429
    finally:
        realtime_hub.unsubscribe(held)
