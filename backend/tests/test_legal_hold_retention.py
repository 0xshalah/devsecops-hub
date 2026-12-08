"""G2 tests: legal hold overrides automatic SARIF retention purge and expired Trash auto-purge; release is audited."""

from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, ScanRun, Service
from app.services.records_service import GRACE_DAYS, purge_expired
from app.services.retention_service import run_sarif_retention_cleanup
from app.services.settings_service import utcnow
from app.services.storage_service import set_storage_adapter_override
from tests.conftest import DEFAULT_TEST_WS_ID


class _FakeStorage:
    def __init__(self) -> None:
        self.deleted: list[tuple[str, str]] = []

    async def delete_object(self, *, bucket: str, key: str) -> None:
        self.deleted.append((bucket, key))


@pytest.mark.asyncio
async def test_legal_hold_blocks_automatic_sarif_retention_and_trash_auto_purge_until_released(owner_cookies):
    fake_storage = _FakeStorage()
    set_storage_adapter_override(fake_storage)
    try:
        now = utcnow()
        old_ts = now - timedelta(days=180)
        svc_id = str(uuid4())
        run_held_id = str(uuid4())
        run_free_id = str(uuid4())
        factory = get_session_factory()
        async with factory() as db:
            db.add(
                Service(
                    id=svc_id,
                    workspace_id=DEFAULT_TEST_WS_ID,
                    name="held-retention-svc",
                    exposure="internal_prod",
                    criticality="high",
                    deleted_at=now - timedelta(days=GRACE_DAYS + 5),
                )
            )
            db.add(
                ScanRun(
                    id=run_held_id,
                    workspace_id=DEFAULT_TEST_WS_ID,
                    service_id=svc_id,
                    provider="jenkins",
                    external_run_id="held-001",
                    scanner_name="semgrep",
                    status="completed",
                    sarif_archive_status="archived",
                    sarif_storage_bucket="sarif-archives",
                    sarif_storage_key="ws/held.sarif.gz",
                    sarif_size_bytes=2048,
                    sarif_archived_at=old_ts,
                )
            )
            db.add(
                ScanRun(
                    id=run_free_id,
                    workspace_id=DEFAULT_TEST_WS_ID,
                    service_id=svc_id,
                    provider="jenkins",
                    external_run_id="free-002",
                    scanner_name="semgrep",
                    status="completed",
                    sarif_archive_status="archived",
                    sarif_storage_bucket="sarif-archives",
                    sarif_storage_key="ws/free.sarif.gz",
                    sarif_size_bytes=1024,
                    sarif_archived_at=old_ts,
                )
            )
            await db.commit()

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
            # Place legal hold on run_held_id and on the expired soft-deleted service
            h_run = await client.post(
                "/api/v1/platform/legal-holds",
                json={"resource_type": "scan_run", "resource_id": run_held_id, "reason": "SEC investigation"},
            )
            assert h_run.status_code == 201, h_run.text
            run_hold_id = h_run.json()["id"]

            h_svc = await client.post(
                "/api/v1/platform/legal-holds",
                json={"resource_type": "service", "resource_id": svc_id, "reason": "Litigation preservation"},
            )
            assert h_svc.status_code == 201, h_svc.text
            svc_hold_id = h_svc.json()["id"]

            # Automatic SARIF retention cleanup MUST skip BOTH runs (since svc_id is held!)
            async with factory() as db:
                res1 = await run_sarif_retention_cleanup(db, workspace_id=DEFAULT_TEST_WS_ID, actor_type="system")
            assert res1["pruned_count"] == 0
            assert res1["held_skipped_count"] == 2
            assert fake_storage.deleted == []

            # Automatic expired Trash purge MUST skip the held service
            async with factory() as db:
                trash1 = await purge_expired(db, workspace_id=DEFAULT_TEST_WS_ID)
            assert trash1["service"] == 0

            # Release service hold (keep scan_run hold on run_held_id)
            rel_svc = await client.post(
                f"/api/v1/platform/legal-holds/{svc_hold_id}/release",
                json={"reason": "Service scope narrowed"},
            )
            assert rel_svc.status_code == 200

            # Now run_free_id is pruned, while run_held_id stays protected!
            async with factory() as db:
                res2 = await run_sarif_retention_cleanup(db, workspace_id=DEFAULT_TEST_WS_ID, actor_type="system")
            assert res2["pruned_count"] == 1
            assert res2["held_skipped_count"] == 1
            assert fake_storage.deleted == [("sarif-archives", "ws/free.sarif.gz")]

            # Release scan_run hold -> audit log recorded + final run can now be pruned
            rel_run = await client.post(
                f"/api/v1/platform/legal-holds/{run_hold_id}/release",
                json={"reason": "Matter closed"},
            )
            assert rel_run.status_code == 200

            async with factory() as db:
                res3 = await run_sarif_retention_cleanup(db, workspace_id=DEFAULT_TEST_WS_ID, actor_type="system")
                trash2 = await purge_expired(db, workspace_id=DEFAULT_TEST_WS_ID)
            assert res3["pruned_count"] == 1
            assert res3["held_skipped_count"] == 0
            assert trash2["service"] == 1

            async with factory() as db:
                actions = list(
                    (
                        await db.execute(
                            select(AuditLog.action).where(
                                AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                                AuditLog.action == "legal_hold.released",
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
            assert len(actions) == 2
    finally:
        set_storage_adapter_override(None)
