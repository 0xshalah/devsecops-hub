"""I4 tests: service accounts (scope/expiry/rotation), break-glass owner with dual-control approval, and session/device controls."""

from datetime import timedelta
import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.config import settings
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, BreakGlassGrant, ServiceAccount, Workspace
from app.services.settings_service import utcnow
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_service_account_scope_expiry_rotation_and_tenant_isolation(owner_cookies):
    other_ws_id = "66666666-6666-4666-8666-666666666666"
    factory = get_session_factory()
    async with factory() as db:
        db.add(Workspace(id=other_ws_id, name="Other SA WS", slug="other-sa-ws", mode="team"))
        await db.commit()
    other_cookies = seed_owner_session(
        auth_mod.auth_store, email="other-sa@devsecops.io", workspace_id=other_ws_id, role="owner"
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner:
        # Owner-only permission rejected with 403
        bad = await owner.post(
            "/api/v1/service-accounts",
            json={"name": "escalate-sa", "scopes": ["findings:read", "members:write"], "expires_in_days": 30},
        )
        assert bad.status_code == 403

        # Create scoped service account (findings:read + scans:trigger)
        created = await owner.post(
            "/api/v1/service-accounts",
            json={"name": "ci-runner", "scopes": ["findings:read", "scans:trigger"], "expires_in_days": 30},
        )
        assert created.status_code == 201, created.text
        sa_id = created.json()["id"]
        token_v1 = created.json()["token"]
        assert token_v1.startswith("dsh_sa_")

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Allowed scope works, disallowed scope is 403
        assert (await client.get("/api/v1/findings", headers={"Authorization": f"Bearer {token_v1}"})).status_code == 200
        assert (await client.get("/api/v1/audit-logs", headers={"Authorization": f"Bearer {token_v1}"})).status_code == 403

    # Cross-tenant 404 on rotate/delete
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as other:
        assert (await other.post(f"/api/v1/service-accounts/{sa_id}/rotate", json={"expires_in_days": 15})).status_code == 404
        assert (await other.delete(f"/api/v1/service-accounts/{sa_id}")).status_code == 404

    # Rotate invalidates v1 immediately and activates v2
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner:
        rot = await owner.post(f"/api/v1/service-accounts/{sa_id}/rotate", json={"expires_in_days": 15})
        assert rot.status_code == 200, rot.text
        token_v2 = rot.json()["token"]
        assert token_v2 != token_v1

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/api/v1/findings", headers={"Authorization": f"Bearer {token_v1}"})).status_code == 401
        assert (await client.get("/api/v1/findings", headers={"Authorization": f"Bearer {token_v2}"})).status_code == 200

    # Force expiry in DB -> token rejected with 401
    async with factory() as db:
        row = await db.get(ServiceAccount, sa_id)
        assert row is not None
        row.expires_at = utcnow() - timedelta(minutes=5)
        await db.commit()

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/api/v1/findings", headers={"Authorization": f"Bearer {token_v2}"})).status_code == 401


@pytest.mark.asyncio
async def test_break_glass_requires_approval_is_audited_and_revocable(owner_cookies):
    appsec_cookies = seed_owner_session(
        auth_mod.auth_store,
        email="oncall-appsec@devsecops.io",
        workspace_id=DEFAULT_TEST_WS_ID,
        role="appsec",
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=appsec_cookies) as appsec:
        # AppSec cannot write security settings normally
        assert (await appsec.patch("/api/v1/settings", json={"timezone": "UTC"})).status_code == 403

        # Request break-glass owner elevation
        req = await appsec.post(
            "/api/v1/break-glass/request",
            json={"reason": "SEV-1 incident containment", "duration_minutes": 30},
        )
        assert req.status_code == 201, req.text
        approval_id = req.json()["approval_id"]

        # Activation BEFORE approval must fail with 409
        premature = await appsec.post("/api/v1/break-glass/activate", json={"approval_id": approval_id})
        assert premature.status_code == 409

    # Owner approves the break-glass request (dual-control: different actor!)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner:
        dec = await owner.post(
            f"/api/v1/approvals/{approval_id}/decision",
            json={"decision": "approved", "reason": "Approved for SEV-1"},
        )
        assert dec.status_code == 200, dec.text

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=appsec_cookies) as appsec:
        activated = await appsec.post("/api/v1/break-glass/activate", json={"approval_id": approval_id})
        assert activated.status_code == 200, activated.text
        grant_id = activated.json()["id"]
        assert activated.json()["role"] == "owner"

        # Now oncall user has owner privileges
        ok_settings = await appsec.patch("/api/v1/settings", json={"timezone": "UTC"})
        assert ok_settings.status_code == 200, ok_settings.text

        # Revoke break-glass restores previous role (appsec)
        revoked = await appsec.post(f"/api/v1/break-glass/{grant_id}/revoke")
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()["restored_role"] == "appsec"
        assert (await appsec.patch("/api/v1/settings", json={"timezone": "UTC"})).status_code == 403

    factory = get_session_factory()
    async with factory() as db:
        actions = set(
            (await db.execute(select(AuditLog.action).where(AuditLog.workspace_id == DEFAULT_TEST_WS_ID)))
            .scalars()
            .all()
        )
        assert {"break_glass.requested", "break_glass.activated", "break_glass.revoked"} <= actions


@pytest.mark.asyncio
async def test_session_device_list_revoke_one_revoke_all_and_idle_timeout():
    cookies_1 = seed_owner_session(
        auth_mod.auth_store, email="sessions-owner@devsecops.io", workspace_id=DEFAULT_TEST_WS_ID, role="owner"
    )
    uid = auth_mod.auth_store.users_by_email["sessions-owner@devsecops.io"]
    ses2, _ = auth_mod.auth_store.create_session(
        user_id=uid, workspace_id=DEFAULT_TEST_WS_ID, user_agent="Mozilla/5.0 Chrome/130", ip_address="10.0.0.2"
    )
    ses3, _ = auth_mod.auth_store.create_session(
        user_id=uid, workspace_id=DEFAULT_TEST_WS_ID, user_agent="curl/8.7", ip_address="10.0.0.3"
    )
    cookies_2 = {auth_mod.ACCESS_COOKIE: auth_mod.issue_access_token(uid, ses2.id, DEFAULT_TEST_WS_ID, "owner")}
    cookies_3 = {auth_mod.ACCESS_COOKIE: auth_mod.issue_access_token(uid, ses3.id, DEFAULT_TEST_WS_ID, "owner")}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        listed = await client.get("/api/v1/profile/sessions", cookies=cookies_1)
        assert listed.status_code == 200
        items = listed.json()["items"]
        assert len(items) == 3
        assert all("device_label" in item for item in items)

        # Revoke one specific session (ses2)
        rev_one = await client.delete(f"/api/v1/profile/sessions/{ses2.id}", cookies=cookies_1)
        assert rev_one.status_code == 200
        assert (await client.get("/api/v1/auth/me", cookies=cookies_2)).status_code == 401
        assert (await client.get("/api/v1/auth/me", cookies=cookies_3)).status_code == 200

        # Revoke all other sessions (keep_current=true)
        rev_others = await client.delete("/api/v1/profile/sessions", params={"keep_current": "true"}, cookies=cookies_1)
        assert rev_others.status_code == 200
        assert (await client.get("/api/v1/auth/me", cookies=cookies_3)).status_code == 401
        assert (await client.get("/api/v1/auth/me", cookies=cookies_1)).status_code == 200

        # Idle timeout expires stale session
        prev_idle = settings.session_idle_timeout_minutes
        settings.session_idle_timeout_minutes = 5
        try:
            for ses in auth_mod.auth_store.sessions.values():
                if ses.user_id == uid and ses.revoked_at is None:
                    ses.last_seen_at = utcnow() - timedelta(minutes=10)
            stale = await client.get("/api/v1/auth/me", cookies=cookies_1)
            assert stale.status_code == 401
        finally:
            settings.session_idle_timeout_minutes = prev_idle
