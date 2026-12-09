"""Phase R1 tests: Last-Event-ID replay after disconnect or simulated backend restart with zero duplicates."""

import json
import httpx
import pytest

from app.main import app
from app.services.realtime_hub import realtime_hub
from app.services.realtime_service import emit_many
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, seed_workspace


@pytest.mark.asyncio
async def test_last_event_id_replays_only_missed_events_after_simulated_restart(owner_cookies):
    realtime_hub.reset_for_tests()
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        rows = await emit_many(
            session,
            [
                {
                    "workspace_id": DEFAULT_TEST_WS_ID,
                    "event_type": "scan_run.created",
                    "resource_type": "scan_run",
                    "resource_id": "replay-1",
                    "payload": {"id": "replay-1"},
                },
                {
                    "workspace_id": DEFAULT_TEST_WS_ID,
                    "event_type": "scan_run.updated",
                    "resource_type": "scan_run",
                    "resource_id": "replay-2",
                    "payload": {"id": "replay-2"},
                },
                {
                    "workspace_id": DEFAULT_TEST_WS_ID,
                    "event_type": "scan_run.completed",
                    "resource_type": "scan_run",
                    "resource_id": "replay-3",
                    "payload": {"id": "replay-3"},
                },
            ],
        )
        await session.commit()

    # Simulate complete backend process restart by wiping all in-memory hub state
    realtime_hub.reset_for_tests()

    cursor = rows[0].sequence
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
        res = await client.get(
            "/api/v1/events/stream?max_events=2",
            headers={"Last-Event-ID": str(cursor)},
        )

    assert res.status_code == 200
    event_rows = []
    for block in res.text.strip().split("\n\n"):
        ev_type = None
        ev_data = None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                ev_data = json.loads(line.split(":", 1)[1].strip())
        if ev_type and ev_type not in {"ready", "heartbeat"} and ev_data:
            event_rows.append((ev_type, ev_data))

    assert [r[1]["resource_id"] for r in event_rows] == ["replay-2", "replay-3"]
    assert len({r[1]["id"] for r in event_rows}) == 2
