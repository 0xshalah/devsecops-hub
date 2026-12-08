"""I1 tests: custom roles / ABAC with explicit permission sets, owner-only ceiling, and tenant isolation."""

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, CustomRole, Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_custom_role_owner_ceiling_and_explicit_permission_matrix(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner:
        # Attempt to grant owner-only permissions MUST be rejected with 403
        for forbidden_perm in ("settings:write_security", "members:write", "records:purge"):
            bad = await owner.post(
                "/api/v1/roles",
                json={
                    "slug": f"escalate-{forbidden_perm.replace(':', '-')}",
                    "name": "Escalation Attempt",
                    "permissions": ["findings:read", forbidden_perm],
                },
            )
            assert bad.status_code == 403, f"Expected 403 for {forbidden_perm}, got {bad.status_code}: {bad.text}"

        # Unknown permission returns 422
        unknown = await owner.post(
            "/api/v1/roles",
            json={"slug": "bad-perm", "name": "Bad Perm", "permissions": ["nonexistent:perm"]},
        )
        assert unknown.status_code == 422

        # Create a valid least-privilege custom role: findings:read + metrics:read + auth:session
        created = await owner.post(
            "/api/v1/roles",
            json={
                "slug": "triage-viewer",
                "name": "Triage Viewer",
                "description": "Read findings and metrics only",
                "permissions": ["findings:read", "metrics:read", "auth:session"],
                "conditions": {"allowed_exposures": ["internal_prod"]},
            },
        )
        assert created.status_code == 201, created.text
        role_data = created.json()
        role_id = role_data["id"]
        assert role_data["role_key"] == "custom:triage-viewer"

        # Patch attempting to add owner-only permission must fail with 403
        bad_patch = await owner.patch(
            f"/api/v1/roles/{role_id}",
            json={"permissions": ["findings:read", "members:write"]},
        )
        assert bad_patch.status_code == 403

        # Assign custom role to a workspace member
        member_cookies = seed_owner_session(
            auth_mod.auth_store,
            email="viewer@devsecops.local",
            workspace_id=DEFAULT_TEST_WS_ID,
            role="custom:triage-viewer",
        )

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=member_cookies) as member:
        # Allowed endpoints succeed
        assert (await member.get("/api/v1/findings")).status_code == 200
        assert (await member.get("/api/v1/metrics/overview")).status_code == 200
        me = await member.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert sorted(me.json()["permissions"]) == ["auth:session", "findings:read", "metrics:read"]

        # Unassigned endpoints are strictly 403
        assert (await member.get("/api/v1/audit-logs")).status_code == 403
        assert (await member.get("/api/v1/connectors")).status_code == 403
        assert (await member.get("/api/v1/members")).status_code == 403
        assert (await member.post("/api/v1/services", json={"name": "nope"})).status_code == 403
        assert (await member.post("/api/v1/roles", json={"slug": "x", "name": "X", "permissions": ["findings:read"]})).status_code == 403

    # Verify audit trail recorded creation
    factory = get_session_factory()
    async with factory() as db:
        actions = set(
            (
                await db.execute(
                    select(AuditLog.action).where(
                        AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                        AuditLog.resource_id == role_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert "custom_role.created" in actions


@pytest.mark.asyncio
async def test_custom_role_cross_tenant_404_and_member_assignment_lifecycle(owner_cookies):
    other_ws_id = "44444444-4444-4444-8444-444444444444"
    factory = get_session_factory()
    async with factory() as db:
        db.add(Workspace(id=other_ws_id, name="Other WS Roles", slug="other-ws-roles", mode="personal"))
        await db.commit()
    other_cookies = seed_owner_session(
        auth_mod.auth_store, email="other-roles@devsecops.local", workspace_id=other_ws_id, role="owner"
    )
    target_cookies = seed_owner_session(
        auth_mod.auth_store, email="engineer@devsecops.local", workspace_id=DEFAULT_TEST_WS_ID, role="developer"
    )
    assert target_cookies  # user exists in auth_store

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner:
        created = await owner.post(
            "/api/v1/roles",
            json={
                "slug": "sbom-reviewer",
                "name": "SBOM Reviewer",
                "permissions": ["sbom:read", "findings:read"],
            },
        )
        assert created.status_code == 201, created.text
        role_id = created.json()["id"]

        # Add member with custom role via /api/v1/members
        added = await owner.post(
            "/api/v1/members",
            json={"email": "engineer@devsecops.local", "role": "custom:sbom-reviewer"},
        )
        assert added.status_code == 201, added.text
        member_id = added.json()["id"]
        assert added.json()["role"] == "custom:sbom-reviewer"

        # Cannot delete custom role while still assigned to a member (409)
        blocked_del = await owner.delete(f"/api/v1/roles/{role_id}")
        assert blocked_del.status_code == 409

        # Reassign member back to developer, then delete custom role cleanly
        patched = await owner.patch(f"/api/v1/members/{member_id}", json={"role": "developer"})
        assert patched.status_code == 200
        deleted = await owner.delete(f"/api/v1/roles/{role_id}")
        assert deleted.status_code == 200

        # Recreate one role to verify cross-tenant 404
        created2 = await owner.post(
            "/api/v1/roles",
            json={"slug": "audit-export", "name": "Audit Export", "permissions": ["evidence:export"]},
        )
        role2_id = created2.json()["id"]

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as other:
        assert (await other.get(f"/api/v1/roles/{role2_id}")).status_code == 404
        assert (await other.patch(f"/api/v1/roles/{role2_id}", json={"name": "Hijack"})).status_code == 404
        assert (await other.delete(f"/api/v1/roles/{role2_id}")).status_code == 404
        listing = await other.get("/api/v1/roles")
        assert listing.status_code == 200
        assert all(item["id"] != role2_id for item in listing.json()["custom_roles"])
