"""G3 tests: DSAR export and audited deletion with purge certificate, legal-hold guard, and tenant isolation."""

import httpx
import pytest
from sqlalchemy import func, select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, Finding, Service, Workspace, WorkspaceMembership
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_dsar_export_and_delete_per_user_and_tenant_with_certificate_and_isolation(owner_cookies):
    other_ws_id = "77777777-7777-4777-8777-777777777777"
    factory = get_session_factory()
    async with factory() as db:
        db.add(Workspace(id=other_ws_id, name="Tenant B DSAR", slug="tenant-b-dsar", mode="team"))
        await db.commit()
    other_cookies = seed_owner_session(
        auth_mod.auth_store, email="other-dsar@devsecops.io", workspace_id=other_ws_id, role="owner"
    )
    dev_cookies = seed_owner_session(
        auth_mod.auth_store, email="subject-user@devsecops.io", workspace_id=DEFAULT_TEST_WS_ID, role="developer"
    )
    subject_uid = auth_mod.auth_store.users_by_email["subject-user@devsecops.io"]

    transport = httpx.ASGITransport(app=app)
    # Seed Workspace A data and Workspace B data
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner_a:
        assert (await owner_a.post("/api/v1/services", json={"name": "ws-a-dsar-svc"})).status_code == 201
        add_m = await owner_a.post(
            "/api/v1/members", json={"email": "subject-user@devsecops.io", "role": "developer"}
        )
        assert add_m.status_code == 201, add_m.text

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as owner_b:
        assert (await owner_b.post("/api/v1/services", json={"name": "ws-b-secret-svc"})).status_code == 201

    # 1. Self-service DSAR export for subject user returns ONLY Workspace A + subject user records
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=dev_cookies) as dev:
        user_exp = await dev.post(
            "/api/v1/platform/dsar/export",
            json={"scope": "user", "subject_user_id": subject_uid},
        )
        assert user_exp.status_code == 200, user_exp.text
        body = user_exp.json()
        assert body["workspace_id"] == DEFAULT_TEST_WS_ID
        assert body["subject_user_id"] == subject_uid
        assert len(body["sha256"]) == 64
        assert "ws-b-secret-svc" not in user_exp.text

        # Developer cannot export tenant-wide bundle (403)
        assert (await dev.post("/api/v1/platform/dsar/export", json={"scope": "tenant"})).status_code == 403

    # 2. Cross-tenant export/delete for subject user in Workspace A from Workspace B returns 404
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as owner_b:
        assert (
            await owner_b.post(
                "/api/v1/platform/dsar/export",
                json={"scope": "user", "subject_user_id": subject_uid},
            )
        ).status_code == 404
        assert (
            await owner_b.post(
                "/api/v1/platform/dsar/delete",
                json={"scope": "user", "subject_user_id": subject_uid, "reason": "cross-tenant probe"},
            )
        ).status_code == 404

    # 3. Tenant-wide export in Workspace A contains ws-a-dsar-svc and ZERO rows from Workspace B
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner_a:
        tenant_exp = await owner_a.post("/api/v1/platform/dsar/export", json={"scope": "tenant"})
        assert tenant_exp.status_code == 200, tenant_exp.text
        t_body = tenant_exp.json()
        assert t_body["counts"]["services"] == 1
        assert "ws-a-dsar-svc" in tenant_exp.text
        assert "ws-b-secret-svc" not in tenant_exp.text

        # Legal hold blocks DSAR delete (409) until released
        hold = await owner_a.post(
            "/api/v1/platform/legal-holds",
            json={"resource_type": "workspace", "reason": "Regulatory freeze"},
        )
        assert hold.status_code == 201
        hold_id = hold.json()["id"]
        blocked_del = await owner_a.post(
            "/api/v1/platform/dsar/delete",
            json={"scope": "user", "subject_user_id": subject_uid, "reason": "GDPR Art 17"},
        )
        assert blocked_del.status_code == 409
        assert (
            await owner_a.post(f"/api/v1/platform/legal-holds/{hold_id}/release", json={"reason": "cleared"})
        ).status_code == 200

        # 4. User DSAR delete removes membership, revokes sessions, returns hashed deletion certificate
        user_del = await owner_a.post(
            "/api/v1/platform/dsar/delete",
            json={"scope": "user", "subject_user_id": subject_uid, "reason": "GDPR Art 17 erasure"},
        )
        assert user_del.status_code == 200, user_del.text
        cert = user_del.json()
        assert cert["deleted_counts"]["memberships"] == 1
        assert len(cert["certificate_sha256"]) == 64
        assert cert["audit_log_id"]

        # 5. Tenant DSAR delete requires matching workspace slug confirmation, wipes Workspace A data, preserves Workspace B
        bad_slug = await owner_a.post(
            "/api/v1/platform/dsar/delete",
            json={"scope": "tenant", "confirm_workspace_slug": "wrong-slug", "reason": "offboard"},
        )
        assert bad_slug.status_code == 409

        tenant_del = await owner_a.post(
            "/api/v1/platform/dsar/delete",
            json={"scope": "tenant", "confirm_workspace_slug": "default-test-ws", "reason": "offboard"},
        )
        assert tenant_del.status_code == 200, tenant_del.text
        t_cert = tenant_del.json()
        assert t_cert["deleted_counts"]["services"] == 1
        assert len(t_cert["certificate_sha256"]) == 64

    # Verify Workspace A services == 0, Workspace B services == 1, and DSAR audit certificates recorded
    async with factory() as db:
        a_svcs = (
            await db.execute(select(func.count(Service.id)).where(Service.workspace_id == DEFAULT_TEST_WS_ID))
        ).scalar_one()
        b_svcs = (
            await db.execute(select(func.count(Service.id)).where(Service.workspace_id == other_ws_id))
        ).scalar_one()
        assert a_svcs == 0
        assert b_svcs == 1
        dsar_actions = set(
            (
                await db.execute(
                    select(AuditLog.action).where(AuditLog.workspace_id == DEFAULT_TEST_WS_ID)
                )
            )
            .scalars()
            .all()
        )
        assert {"dsar.exported", "dsar.deleted"} <= dsar_actions
