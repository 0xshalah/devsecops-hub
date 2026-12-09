"""Phase R1 tests: transactional outbox commit/rollback atomicity, payload sanitization, batch emit, retention."""

from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select

from app.models.domain import RealtimeEvent
from app.services.realtime_hub import realtime_hub
from app.services.realtime_service import (
    cleanup_expired_realtime_events,
    emit_many,
    emit_realtime_event,
)
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, seed_workspace


@pytest.mark.asyncio
async def test_outbox_rollback_discards_event_and_commit_publishes():
    realtime_hub.reset_for_tests()
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await session.commit()

    sub = realtime_hub.subscribe(DEFAULT_TEST_WS_ID, "user-1")
    try:
        # 1. Emit then rollback -> zero rows in DB, zero events published
        async with db() as session:
            await emit_realtime_event(
                session,
                workspace_id=DEFAULT_TEST_WS_ID,
                event_type="scan_run.created",
                resource_type="scan_run",
                resource_id="run-rollback",
                payload={"id": "run-rollback", "status": "completed"},
            )
            await session.rollback()

        assert sub.queue.empty()
        async with db() as session:
            rows = (
                await session.execute(
                    select(RealtimeEvent).where(RealtimeEvent.resource_id == "run-rollback")
                )
            ).scalars().all()
            assert rows == []

        # 2. Emit then commit -> persisted AND published to hub AFTER commit
        async with db() as session:
            row = await emit_realtime_event(
                session,
                workspace_id=DEFAULT_TEST_WS_ID,
                event_type="scan_run.created",
                resource_type="scan_run",
                resource_id="run-commit",
                payload={"id": "run-commit", "status": "completed"},
            )
            # Before commit, subscriber must NOT have received it!
            assert sub.queue.empty()
            await session.commit()

        received = sub.queue.get_nowait()
        assert received is not None
        assert received["id"] == row.id
        assert received["sequence"] == row.sequence
        assert received["event_type"] == "scan_run.created"
        assert received["resource_id"] == "run-commit"
    finally:
        realtime_hub.unsubscribe(sub)


@pytest.mark.asyncio
async def test_outbox_sanitizes_secrets_and_pii_and_prunes_expired():
    realtime_hub.reset_for_tests()
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        created = await emit_many(
            session,
            [
                {
                    "workspace_id": DEFAULT_TEST_WS_ID,
                    "event_type": "finding.created",
                    "resource_type": "finding",
                    "resource_id": "f-1",
                    "payload": {
                        "id": "f-1",
                        "severity": "critical",
                        "token": "must_be_dropped",
                        "build_url": "http://jenkins:8080/job/ci/1/",
                        "raw_sarif": {"runs": []},
                        "email": "alice@example.com",
                        "note": "Authorization: Bearer supersecretvalue12345 contact bob@example.com",
                    },
                },
                {
                    "workspace_id": DEFAULT_TEST_WS_ID,
                    "event_type": "overview.changed",
                    "resource_type": "overview",
                    "resource_id": None,
                    "payload": {"reason": "scan_completed"},
                },
            ],
        )
        # Age the first event into expiry
        created[0].expires_at = datetime.now(timezone.utc) - timedelta(hours=2)
        await session.commit()

    async with db() as session:
        first = await session.get(RealtimeEvent, created[0].id)
        assert first is not None
        assert "token" not in first.payload
        assert "build_url" not in first.payload
        assert "raw_sarif" not in first.payload
        assert "email" not in first.payload
        assert "supersecretvalue12345" not in str(first.payload)
        assert "bob@example.com" not in str(first.payload)

        deleted = await cleanup_expired_realtime_events(session)
        await session.commit()
        session.expire_all()
        assert deleted >= 1
        assert await session.get(RealtimeEvent, created[0].id) is None
        assert await session.get(RealtimeEvent, created[1].id) is not None
