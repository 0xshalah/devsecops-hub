"""P3 tests: DB-backed background job queue, worker, retries, timeout, DLQ, replay, and metrics."""

import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.config import settings
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, BackgroundJob, Workspace
from app.services.job_queue_service import process_due_jobs, refresh_queue_metrics
from app.services.settings_service import utcnow
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_async_evidence_job_returns_202_and_worker_produces_artifact(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        enqueued = await client.post(
            "/api/v1/evidence/export/async",
            json={"format": "markdown", "window": "30d"},
        )
        assert enqueued.status_code == 202, enqueued.text
        job = enqueued.json()
        assert job["status"] == "queued"
        assert job["job_type"] == "evidence"
        job_id = job["id"]

        run_resp = await client.post("/api/v1/jobs/worker/run", json={"limit": 5})
        assert run_resp.status_code == 200, run_resp.text
        assert run_resp.json()["processed"] >= 1

        detail = await client.get(f"/api/v1/jobs/{job_id}")
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body["status"] == "succeeded"
        assert body["has_artifact"] is True
        assert body["result"]["sha256"]

        artifact = await client.get(f"/api/v1/jobs/{job_id}/artifact")
        assert artifact.status_code == 200
        assert artifact.headers.get("x-evidence-sha256") == body["result"]["sha256"]
        assert len(artifact.content) > 20

        # Verify digest, archive, and retest job types enqueue with 202 and process cleanly
        for job_type, payload in [
            ("archive", {}),
            ("digest", {}),
            ("retest", {"dry_run": True}),
        ]:
            resp = await client.post("/api/v1/jobs", json={"job_type": job_type, "payload": payload})
            assert resp.status_code == 202, resp.text
            assert resp.json()["status"] == "queued"

        drain = await client.post("/api/v1/jobs/worker/run", json={"limit": 10})
        assert drain.status_code == 200, drain.text
        assert drain.json()["succeeded"] >= 3


@pytest.mark.asyncio
async def test_forced_failure_retries_into_dlq_is_visible_and_replays(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        created = await client.post(
            "/api/v1/jobs",
            json={"job_type": "digest", "payload": {}, "max_attempts": 2, "timeout_seconds": 5},
        )
        assert created.status_code == 202, created.text
        job_id = created.json()["id"]

        async def _always_fail(_db, _job):
            raise RuntimeError("simulated downstream outage")

        factory = get_session_factory()
        async with factory() as db:
            processed_1 = await process_due_jobs(
                db,
                limit=5,
                workspace_id=DEFAULT_TEST_WS_ID,
                handlers={"digest": _always_fail},
                backoff_base_seconds=0.0,
            )
            assert len(processed_1) == 1
            assert processed_1[0].status == "queued"
            assert processed_1[0].attempt_count == 1
            assert "simulated downstream outage" in (processed_1[0].last_error or "")

            processed_2 = await process_due_jobs(
                db,
                limit=5,
                workspace_id=DEFAULT_TEST_WS_ID,
                now=utcnow() + timedelta(seconds=10),
                handlers={"digest": _always_fail},
                backoff_base_seconds=0.0,
            )
            assert len(processed_2) == 1
            assert processed_2[0].status == "dead_letter"
            assert processed_2[0].attempt_count == 2
            await refresh_queue_metrics(db)

        dlq_list = await client.get("/api/v1/jobs", params={"status": "dead_letter"})
        assert dlq_list.status_code == 200, dlq_list.text
        dlq_body = dlq_list.json()
        assert any(item["id"] == job_id for item in dlq_body["items"])
        assert dlq_body["counts"]["dead_letter"] >= 1

        metrics = await client.get("/metrics")
        assert metrics.status_code == 200
        assert "job_queue_dlq_depth" in metrics.text
        assert 'job_queue_depth{job_type="digest",status="dead_letter"}' in metrics.text

        replayed = await client.post(f"/api/v1/jobs/{job_id}/replay")
        assert replayed.status_code == 202, replayed.text
        assert replayed.json()["status"] == "queued"
        assert replayed.json()["attempt_count"] == 0

        drained = await client.post("/api/v1/jobs/worker/run", json={"limit": 5})
        assert drained.status_code == 200, drained.text
        final_job = (await client.get(f"/api/v1/jobs/{job_id}")).json()
        assert final_job["status"] == "succeeded"

        async with factory() as db:
            actions = set(
                (
                    await db.execute(
                        select(AuditLog.action).where(
                            AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                            AuditLog.resource_id == job_id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert {"job.enqueued", "job.dead_lettered", "job.replayed", "job.succeeded"} <= actions


@pytest.mark.asyncio
async def test_job_timeout_transitions_to_dlq(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        created = await client.post(
            "/api/v1/jobs",
            json={"job_type": "digest", "payload": {}, "max_attempts": 1, "timeout_seconds": 1},
        )
        assert created.status_code == 202
        job_id = created.json()["id"]

        async def _too_slow(_db, _job):
            await asyncio.sleep(2.5)
            return {"never": True}

        factory = get_session_factory()
        async with factory() as db:
            ran = await process_due_jobs(
                db,
                limit=5,
                workspace_id=DEFAULT_TEST_WS_ID,
                handlers={"digest": _too_slow},
                backoff_base_seconds=0.0,
            )
            assert len(ran) == 1
            assert ran[0].id == job_id
            assert ran[0].status == "dead_letter"
            assert "timed out" in (ran[0].last_error or "").lower()


@pytest.mark.asyncio
async def test_job_queue_tenant_isolation_rbac_and_cron_auth(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner_client:
        created = await owner_client.post(
            "/api/v1/evidence/export/async", json={"format": "markdown", "window": "30d"}
        )
        assert created.status_code == 202
        job_id = created.json()["id"]

    other_ws_id = "22222222-2222-4222-8222-222222222222"
    factory = get_session_factory()
    async with factory() as db:
        db.add(Workspace(id=other_ws_id, name="Other WS", slug="other-ws", mode="personal"))
        await db.commit()

    other_cookies = seed_owner_session(
        auth_mod.auth_store, email="other@devsecops.local", workspace_id=other_ws_id, role="owner"
    )
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as other_client:
        assert (await other_client.get(f"/api/v1/jobs/{job_id}")).status_code == 404
        assert (await other_client.get(f"/api/v1/jobs/{job_id}/artifact")).status_code == 404
        assert (await other_client.post(f"/api/v1/jobs/{job_id}/replay")).status_code == 404
        listing = await other_client.get("/api/v1/jobs")
        assert listing.status_code == 200
        assert all(item["id"] != job_id for item in listing.json()["items"])

    auditor_cookies = seed_owner_session(
        auth_mod.auth_store, email="auditor@devsecops.local", workspace_id=DEFAULT_TEST_WS_ID, role="auditor"
    )
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=auditor_cookies) as aud_client:
        assert (await aud_client.post("/api/v1/jobs", json={"job_type": "archive", "payload": {}})).status_code == 403
        assert (await aud_client.post(f"/api/v1/jobs/{job_id}/replay")).status_code == 403

    prev_secret = settings.cron_secret
    settings.cron_secret = "p3-test-cron-secret"
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as anon:
            assert (await anon.post("/api/v1/cron/jobs")).status_code == 401
            ok = await anon.post(
                "/api/v1/cron/jobs",
                headers={"Authorization": "Bearer p3-test-cron-secret"},
            )
            assert ok.status_code == 200, ok.text
            assert ok.json()["processed"] >= 1
    finally:
        settings.cron_secret = prev_secret
