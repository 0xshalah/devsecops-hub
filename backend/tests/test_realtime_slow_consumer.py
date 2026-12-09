"""Phase R1 tests: slow consumer overflow disconnects slow subscriber without blocking publisher or fast clients."""

import pytest

from app.services.realtime_hub import realtime_hub


@pytest.mark.asyncio
async def test_slow_consumer_overflow_closes_without_blocking_healthy_subscribers():
    realtime_hub.reset_for_tests()
    ws = "ws-slow-test"
    slow = realtime_hub.subscribe(ws, "slow-user", queue_size=2)
    fast = realtime_hub.subscribe(ws, "fast-user", queue_size=50)
    try:
        for i in range(1, 11):
            realtime_hub.publish(
                {
                    "id": f"ev-{i}",
                    "sequence": i,
                    "workspace_id": ws,
                    "event_type": "overview.changed",
                    "resource_type": "overview",
                    "resource_id": None,
                    "payload": {"i": i},
                }
            )
        assert slow.closed is True
        assert fast.closed is False
        assert fast.queue.qsize() == 10
        assert realtime_hub.active_counts(ws)["workspace"] == 1
    finally:
        realtime_hub.unsubscribe(slow)
        realtime_hub.unsubscribe(fast)
