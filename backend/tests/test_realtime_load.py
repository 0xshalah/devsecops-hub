"""Phase R5 test: 50 concurrent subscribers receive 100 events with p95 <= 1s and zero leaked connections."""

import math
import time
import pytest

from app.core.config import settings
from app.services.realtime_hub import realtime_hub
from app.services.realtime_service import emit_realtime_event
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, seed_workspace


@pytest.mark.asyncio
async def test_50_subscribers_receive_100_events_under_1s_p95_with_no_leaks(monkeypatch):
    realtime_hub.reset_for_tests()
    monkeypatch.setattr(settings, "realtime_max_sse_per_workspace", 80)
    monkeypatch.setattr(settings, "realtime_max_sse_per_user", 80)
    monkeypatch.setattr(settings, "realtime_subscriber_queue_size", 200)

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await session.commit()

    subs = [realtime_hub.subscribe(DEFAULT_TEST_WS_ID, f"load-user-{i}") for i in range(50)]
    latencies_ms: list[float] = []
    try:
        for idx in range(100):
            t0 = time.perf_counter()
            async with db() as session:
                await emit_realtime_event(
                    session,
                    workspace_id=DEFAULT_TEST_WS_ID,
                    event_type="scan_run.completed",
                    resource_type="scan_run",
                    resource_id=f"bench-{idx}",
                    payload={"id": f"bench-{idx}", "status": "completed"},
                )
                await session.commit()
            for sub in subs:
                ev = sub.queue.get_nowait()
                assert ev is not None and ev["resource_id"] == f"bench-{idx}"
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    finally:
        for sub in subs:
            realtime_hub.unsubscribe(sub)

    assert len(latencies_ms) == 5000
    latencies_ms.sort()
    p95 = latencies_ms[math.ceil(0.95 * len(latencies_ms)) - 1]
    p99 = latencies_ms[math.ceil(0.99 * len(latencies_ms)) - 1]
    assert p95 <= 1000.0, f"p95 exceeded 1s: {p95:.2f}ms"
    assert p99 <= 2000.0, f"p99 exceeded 2s: {p99:.2f}ms"
    assert realtime_hub.active_counts(DEFAULT_TEST_WS_ID)["workspace"] == 0
