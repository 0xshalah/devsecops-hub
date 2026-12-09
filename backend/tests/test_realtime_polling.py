"""Phase R1 tests: polling fallback /api/v1/events/poll ordering, pagination has_more, cache headers."""

import httpx
import pytest

from app.main import app
from app.services.realtime_service import emit_many
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, seed_workspace


@pytest.mark.asyncio
async def test_polling_returns_ordered_events_pagination_and_no_store(owner_cookies):
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        rows = await emit_many(
            session,
            [
                {
                    "workspace_id": DEFAULT_TEST_WS_ID,
                    "event_type": "scan_run.created",
                    "resource_type": "scan_run",
                    "resource_id": f"poll-run-{i}",
                    "payload": {"id": f"poll-run-{i}", "index": i},
                }
                for i in range(5)
            ],
        )
        await session.commit()

    start_cursor = rows[0].sequence - 1
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", cookies=owner_cookies) as client:
        p1 = await client.get(f"/api/v1/events/poll?after_sequence={start_cursor}&limit=3")
        assert p1.status_code == 200
        assert p1.headers.get("cache-control") == "no-store"
        body1 = p1.json()
        assert len(body1["items"]) == 3
        assert body1["has_more"] is True
        seqs1 = [it["sequence"] for it in body1["items"]]
        assert seqs1 == sorted(seqs1)

        p2 = await client.get(f"/api/v1/events/poll?after_sequence={body1['next_sequence']}&limit=3")
        assert p2.status_code == 200
        body2 = p2.json()
        assert len(body2["items"]) == 2
        assert body2["has_more"] is False
        assert [it["resource_id"] for it in body1["items"] + body2["items"]] == [
            f"poll-run-{i}" for i in range(5)
        ]
