"""Phase R2 tests: notifications emit exactly one local outbox event with zero InsForge keys configured."""

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.domain import RealtimeEvent
from app.services.in_app_notification_service import emit_workspace_notification
from app.services.realtime_hub import realtime_hub
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, seed_workspace


@pytest.mark.asyncio
async def test_notification_emits_local_realtime_event_without_insforge(monkeypatch):
    realtime_hub.reset_for_tests()
    monkeypatch.setattr(settings, "insforge_url", "")
    monkeypatch.setattr(settings, "insforge_service_key", "")

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await session.commit()

    sub = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "listener-browser-b")
    try:
        async with db() as session:
            count = await emit_workspace_notification(
                session,
                workspace_id=DEFAULT_TEST_WS_ID,
                event_type="kev_detected",
                severity="critical",
                title="KEV CVE-2026-0001 detected",
                body="Critical exploited vulnerability in payments-api",
                action_url="/dashboard/findings",
                commit=True,
            )
            assert count >= 1

        delivered = sub.queue.get_nowait()
        assert delivered is not None
        assert delivered["event_type"] == "notification.created"
        assert delivered["resource_type"] == "notification"
        assert delivered["payload"]["severity"] == "critical"
        assert delivered["payload"]["event_type"] == "kev_detected"
        assert sub.queue.empty()

        async with db() as session:
            rows = (
                await session.execute(
                    select(RealtimeEvent).where(
                        RealtimeEvent.workspace_id == DEFAULT_TEST_WS_ID,
                        RealtimeEvent.event_type == "notification.created",
                    )
                )
            ).scalars().all()
            assert len(rows) == 1
    finally:
        realtime_hub.unsubscribe(sub)
