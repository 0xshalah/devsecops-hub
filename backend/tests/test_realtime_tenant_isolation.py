"""Phase R1 tests: strict tenant isolation across SSE and polling (cross-workspace returns 404 and zero cross-leak)."""

import httpx
import pytest

from app.main import app
from app.services.realtime_hub import realtime_hub
from app.services.realtime_service import emit_realtime_event
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, make_id, seed_workspace


@pytest.mark.asyncio
async def test_workspace_b_events_never_leak_to_workspace_a_and_foreign_workspace_is_404(owner_cookies):
    realtime_hub.reset_for_tests()
    ws_b = make_id("ws-rt-b")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_workspace(session, ws_b)
        ev_b = await emit_realtime_event(
            session,
            workspace_id=ws_b,
            event_type="finding.created",
            resource_type="finding",
            resource_id="secret-finding-b",
            payload={"id": "secret-finding-b", "severity": "critical"},
        )
        ev_a = await emit_realtime_event(
            session,
            workspace_id=DEFAULT_TEST_WS_ID,
            event_type="finding.created",
            resource_type="finding",
            resource_id="finding-a",
            payload={"id": "finding-a", "severity": "high"},
        )
        await session.commit()

    sub_a = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "user-a")
    try:
        async with db() as session:
            await emit_realtime_event(
                session,
                workspace_id=ws_b,
                event_type="notification.created",
                resource_type="notification",
                resource_id="notif-b-live",
                payload={"id": "notif-b-live", "severity": "critical"},
            )
            await session.commit()
        assert sub_a.queue.empty()
    finally:
        realtime_hub.unsubscribe(sub_a)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
        poll_a = await client.get(f"/api/v1/events/poll?after_sequence={ev_b.sequence - 1}&limit=50")
        assert poll_a.status_code == 200
        ids_a = {it["resource_id"] for it in poll_a.json()["items"]}
        assert "finding-a" in ids_a
        assert "secret-finding-b" not in ids_a

        # Requesting workspace B explicitly returns 404 on both poll and stream
        foreign_poll = await client.get(f"/api/v1/events/poll?workspace_id={ws_b}&after_sequence=0")
        assert foreign_poll.status_code == 404
        foreign_stream = await client.get(f"/api/v1/events/stream?workspace_id={ws_b}")
        assert foreign_stream.status_code == 404
        assert ev_a.sequence > 0
