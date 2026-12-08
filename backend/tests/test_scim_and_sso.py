"""I3 tests: SCIM 2.0 user/group provisioning, session revocation on deprovision, and per-workspace SSO enforcement."""

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, SCIMGroup, SCIMToken, SCIMUser, Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_scim_user_and_group_lifecycle_and_deprovision_revokes_sessions(owner_cookies):
    other_ws_id = "55555555-5555-4555-8555-555555555555"
    factory = get_session_factory()
    async with factory() as db:
        db.add(Workspace(id=other_ws_id, name="Other SCIM WS", slug="other-scim-ws", mode="team"))
        await db.commit()
    other_cookies = seed_owner_session(
        auth_mod.auth_store, email="other-scim@devsecops.io", workspace_id=other_ws_id, role="owner"
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as owner:
        tok = await owner.post("/api/v1/scim/tokens", json={"name": "okta-prod"})
        assert tok.status_code == 201, tok.text
        scim_token = tok.json()["token"]
        assert scim_token.startswith("dsh_scim_")

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as other_owner:
        other_tok = await other_owner.post("/api/v1/scim/tokens", json={"name": "other-idp"})
        assert other_tok.status_code == 201
        other_scim_token = other_tok.json()["token"]

    scim_headers = {"Authorization": f"Bearer {scim_token}"}
    other_scim_headers = {"Authorization": f"Bearer {other_scim_token}"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Unauthenticated SCIM rejected with 401
        assert (await client.get("/api/v1/scim/v2/Users")).status_code == 401

        # 1. SCIM Create User
        created = await client.post(
            "/api/v1/scim/v2/Users",
            headers=scim_headers,
            json={
                "externalId": "okta-u-101",
                "userName": "alice.scim@devsecops.io",
                "displayName": "Alice SCIM",
                "active": True,
                "role": "developer",
            },
        )
        assert created.status_code == 201, created.text
        scim_user = created.json()
        scim_user_id = scim_user["id"]
        assert scim_user["userName"] == "alice.scim@devsecops.io"
        assert "urn:ietf:params:scim:schemas:core:2.0:User" in scim_user["schemas"]

        # Create active session for Alice and verify she can call /api/v1/auth/me
        alice_uid = auth_mod.auth_store.users_by_email["alice.scim@devsecops.io"]
        ses, _refresh = auth_mod.auth_store.create_session(
            user_id=alice_uid, workspace_id=DEFAULT_TEST_WS_ID, user_agent="browser", ip_address="127.0.0.1"
        )
        alice_access = auth_mod.issue_access_token(alice_uid, ses.id, DEFAULT_TEST_WS_ID, "developer")
        me_before = await client.get("/api/v1/auth/me", cookies={auth_mod.ACCESS_COOKIE: alice_access})
        assert me_before.status_code == 200, me_before.text

        # Cross-tenant SCIM token gets 404 on Workspace A's SCIM user
        assert (await client.get(f"/api/v1/scim/v2/Users/{scim_user_id}", headers=other_scim_headers)).status_code == 404

        # 2. SCIM Groups: Create -> Patch members -> Delete
        grp = await client.post(
            "/api/v1/scim/v2/Groups",
            headers=scim_headers,
            json={
                "displayName": "AppSec Engineers",
                "mappedRole": "appsec",
                "members": [{"value": scim_user_id}],
            },
        )
        assert grp.status_code == 201, grp.text
        grp_id = grp.json()["id"]
        assert (await client.get(f"/api/v1/scim/v2/Groups/{grp_id}", headers=other_scim_headers)).status_code == 404

        grp_patch = await client.patch(
            f"/api/v1/scim/v2/Groups/{grp_id}",
            headers=scim_headers,
            json={"displayName": "Core AppSec", "members": [{"value": scim_user_id}]},
        )
        assert grp_patch.status_code == 200, grp_patch.text
        assert grp_patch.json()["displayName"] == "Core AppSec"

        # 3. SCIM PATCH User active=False -> deprovision revokes Alice's active session immediately!
        deprov = await client.patch(
            f"/api/v1/scim/v2/Users/{scim_user_id}",
            headers=scim_headers,
            json={
                "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
                "Operations": [{"op": "replace", "path": "active", "value": False}],
            },
        )
        assert deprov.status_code == 200, deprov.text
        assert deprov.json()["active"] is False

        # Alice's existing session cookie MUST now fail with 401
        me_after = await client.get("/api/v1/auth/me", cookies={auth_mod.ACCESS_COOKIE: alice_access})
        assert me_after.status_code == 401

        # 4. SCIM DELETE User & Group
        assert (await client.delete(f"/api/v1/scim/v2/Users/{scim_user_id}", headers=scim_headers)).status_code == 204
        assert (await client.get(f"/api/v1/scim/v2/Users/{scim_user_id}", headers=scim_headers)).status_code == 404
        assert (await client.delete(f"/api/v1/scim/v2/Groups/{grp_id}", headers=scim_headers)).status_code == 204

    async with factory() as db:
        actions = set(
            (await db.execute(select(AuditLog.action).where(AuditLog.workspace_id == DEFAULT_TEST_WS_ID)))
            .scalars()
            .all()
        )
        assert {"scim.token_created", "scim.user_provisioned", "scim.user_deprovisioned", "scim.user_deleted"} <= actions


@pytest.mark.asyncio
async def test_workspace_sso_enforcement_rejects_local_password_login():
    owner_cookies = seed_owner_session(
        auth_mod.auth_store, email="sso-owner@devsecops.io", workspace_id=DEFAULT_TEST_WS_ID, role="owner"
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Before SSO enforcement, password login works
        ok_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "sso-owner@devsecops.io", "password": "StrongPass!2026#Sec"},
        )
        assert ok_login.status_code == 200, ok_login.text

        # Owner enables sso_enforced on workspace settings
        patched = await client.patch(
            "/api/v1/settings",
            cookies=owner_cookies,
            json={"sso_enforced": True, "sso_provider": "oidc"},
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["sso_enforced"] is True
        assert patched.json()["sso_provider"] == "oidc"

        # Now local password login MUST be rejected with 403
        blocked = await client.post(
            "/api/v1/auth/login",
            json={"email": "sso-owner@devsecops.io", "password": "StrongPass!2026#Sec"},
        )
        assert blocked.status_code == 403, blocked.text
        assert "sso" in blocked.text.lower()
