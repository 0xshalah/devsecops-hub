"""Phase R4 tests: Jenkins build monitor and stop route emit build.* events to realtime_events outbox without raw logs."""

import json
from pathlib import Path
import httpx
import pytest

from app.core.config import settings
from app.main import app
from app.models.domain import CIBuild
from app.routes import ci_builds as ci_builds_route
from app.services import jenkins_builds, jenkins_monitor
from app.services.realtime_hub import realtime_hub
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, make_id, seed_connector, seed_workspace

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "jenkins"


def _resp(status: int, *, json_body: dict | None = None, text: str | None = None, headers: dict | None = None) -> httpx.Response:
    req = httpx.Request("GET", "http://jenkins.local:8080/api/json")
    if json_body is not None:
        return httpx.Response(status, json=json_body, headers=headers or {}, request=req)
    return httpx.Response(status, text=text or "", headers=headers or {}, request=req)


@pytest.mark.asyncio
async def test_build_monitor_and_stop_emit_realtime_outbox_events_without_raw_log(owner_cookies, monkeypatch):
    realtime_hub.reset_for_tests()
    conn_id = make_id("jk-rt-b")
    build_id = make_id("build-rt-1")
    stop_build_id = make_id("build-rt-stop")

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="RT Jenkins",
            base_url="http://jenkins.local:8080",
            api_token="admin:secret",
        )
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                queue_id="777",
                queue_url="http://jenkins.local:8080/queue/item/777/",
                status="queued",
            )
        )
        session.add(
            CIBuild(
                id=stop_build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                build_number=88,
                build_url="http://jenkins.local:8080/job/devsecops-hub-ci/88/",
                status="running",
            )
        )
        await session.commit()

    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins.local")
    q_exec = json.loads((FIXTURES / "queue_executable.json").read_text(encoding="utf-8"))
    b_ok = json.loads((FIXTURES / "build_success.json").read_text(encoding="utf-8"))
    wf = json.loads((FIXTURES / "wfapi_describe.json").read_text(encoding="utf-8"))
    log1 = "RAW_CONSOLE_SHOULD_NOT_BE_IN_REALTIME_EVENTS\n"

    async def fake_safe_request(method, url, **kwargs):  # noqa: ANN001, ANN003
        if "/queue/item/777/api/json" in url:
            return _resp(200, json_body=q_exec)
        if "/wfapi/describe" in url:
            return _resp(200, json_body=wf)
        if "/logText/progressiveText" in url:
            return _resp(200, text=log1, headers={"X-Text-Size": str(len(log1.encode())), "X-More-Data": "false"})
        if "/api/json" in url:
            return _resp(200, json_body=b_ok)
        return _resp(404)

    monkeypatch.setattr(jenkins_builds, "safe_request", fake_safe_request)
    async def fake_stop(*args, **kwargs):  # noqa: ANN002, ANN003
        return 200
    monkeypatch.setattr(ci_builds_route, "stop_build", fake_stop)

    sub = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "browser-a")
    try:
        async with db() as session:
            await jenkins_monitor.poll_single_build(session, build_id, worker_id="w-rt")

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
            stop_res = await client.post(f"/api/v1/ci/builds/{stop_build_id}/stop", json={"reason": "test stop"})
            assert stop_res.status_code == 200

        seen = []
        while not sub.queue.empty():
            seen.append(sub.queue.get_nowait())
        types = {e["event_type"] for e in seen}
        assert {"build.started", "build.stage", "build.artifact", "build.completed", "build.stopped"} <= types
        for ev in seen:
            blob = json.dumps(ev)
            assert "RAW_CONSOLE_SHOULD_NOT_BE_IN_REALTIME_EVENTS" not in blob
            assert "build_url" not in blob
            assert "queue_url" not in blob
    finally:
        realtime_hub.unsubscribe(sub)
