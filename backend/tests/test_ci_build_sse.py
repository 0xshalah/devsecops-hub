"""Phase B2 SSE tests: snapshot, stage, log, heartbeat, done, Last-Event-ID resume, and headers."""

import asyncio
import httpx
import pytest

from app.main import app
from app.models.domain import CIBuild, CIBuildLogChunk
from app.routes import ci_builds as ci_builds_route
from app.services.jenkins_monitor import build_event_bus
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, make_id, seed_workspace


@pytest.mark.asyncio
async def test_sse_terminal_build_emits_snapshot_log_and_done(owner_cookies):
    build_id = make_id("sse-term")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                job_name="devsecops-hub-ci",
                build_number=99,
                status="success",
                result="success",
                duration_ms=4200,
                stage_json=[{"id": "1", "order": 1, "name": "Checkout", "parent_name": None, "status": "success", "duration_ms": 500}],
                log_bytes=20,
            )
        )
        session.add(
            CIBuildLogChunk(
                id=make_id("sse-chk-1"),
                workspace_id=DEFAULT_TEST_WS_ID,
                build_id=build_id,
                seq=1,
                start_offset=0,
                content="line1\n",
            )
        )
        session.add(
            CIBuildLogChunk(
                id=make_id("sse-chk-2"),
                workspace_id=DEFAULT_TEST_WS_ID,
                build_id=build_id,
                seq=2,
                start_offset=6,
                content="line2\n",
            )
        )
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        resp = await client.get(
            f"/api/v1/ci/builds/{build_id}/events",
            headers={"Last-Event-ID": "1"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-store"
        assert resp.headers["x-accel-buffering"] == "no"
        body = resp.text
        assert "event: snapshot" in body
        assert "id: 2\nevent: log" in body
        assert "id: 1\nevent: log" not in body
        assert "event: done" in body


@pytest.mark.asyncio
async def test_sse_live_build_emits_heartbeat_stage_log_and_done(owner_cookies, monkeypatch):
    build_id = make_id("sse-live")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                job_name="devsecops-hub-ci",
                build_number=100,
                status="running",
            )
        )
        await session.commit()

    monkeypatch.setattr(ci_builds_route, "SSE_HEARTBEAT_SECONDS", 0.05)

    async def publisher():
        await asyncio.sleep(0.12)
        build_event_bus.publish(build_id, "stage", {"stages": [{"id": "1", "name": "Checkout", "status": "running"}]})
        build_event_bus.publish(build_id, "log", {"seq": 1, "start": 0, "text": "hello live\n", "next_start": 11}, event_id="1")
        build_event_bus.publish(build_id, "done", {"status": "success", "result": "success"})

    pub_task = asyncio.create_task(publisher())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        resp = await client.get(f"/api/v1/ci/builds/{build_id}/events")
    await pub_task

    assert resp.status_code == 200
    body = resp.text
    assert "event: snapshot" in body
    assert "event: heartbeat" in body
    assert "event: stage" in body
    assert "event: log" in body
    assert "event: done" in body
