from uuid import NAMESPACE_DNS, uuid4, uuid5

import httpx
import pytest

from app.core.auth import ACCESS_COOKIE, REFRESH_COOKIE, auth_store
from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import FND_001, db, seed_realistic_findings, seed_workspace

WS_OTHER = str(uuid5(NAMESPACE_DNS, "devsecops-hub.test.ws_other"))


@pytest.mark.asyncio
async def test_setup_once_register_disabled_and_httponly_cookie_login():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        boot = await client.get("/api/v1/auth/bootstrap-status")
        assert boot.json() == {"needs_setup": True, "allow_self_signup": False}

        setup_payload = {
            "full_name": "Admin One",
            "email": "admin@devsecops.example.com",
            "password": "SuperStrongPass!2026",
            "workspace_name": "Primary SecOps",
            "mode": "personal",
        }
        r1 = await client.post("/api/v1/auth/setup", json=setup_payload)
        assert r1.status_code == 201
        body = r1.json()
        assert "token" not in str(body).lower()
        assert ACCESS_COOKIE in r1.cookies and REFRESH_COOKIE in r1.cookies
        assert any("httponly" in h.lower() for h in r1.headers.get_list("set-cookie"))

        # Second setup attempt MUST fail with 403
        r2 = await client.post("/api/v1/auth/setup", json=setup_payload)
        assert r2.status_code == 403

        # Self-signup disabled -> 403
        r_reg = await client.post(
            "/api/v1/auth/register",
            json={"full_name": "Outsider", "email": "out@example.com", "password": "SuperStrongPass!2026"},
        )
        assert r_reg.status_code == 403


@pytest.mark.asyncio
async def test_refresh_rotation_reuse_detection_and_logout():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/v1/auth/setup",
            json={
                "full_name": "Owner",
                "email": "owner@devsecops.example.com",
                "password": "SuperStrongPass!2026",
                "workspace_name": "SecOps",
            },
        )
        old_refresh = client.cookies.get(REFRESH_COOKIE)
        assert old_refresh

        # Rotate refresh token
        r_ref = await client.post("/api/v1/auth/refresh")
        assert r_ref.status_code == 200
        new_access = client.cookies.get(ACCESS_COOKIE)
        assert new_access

        # Reuse old revoked refresh token -> 401 + whole family revoked + audit logged
        r_reuse = await client.post("/api/v1/auth/refresh", cookies={REFRESH_COOKIE: old_refresh})
        assert r_reuse.status_code == 401
        assert any(a["action"] == "refresh_token_reuse_detected" for a in auth_store.audit_logs)

        # Even the previously issued new_access is now invalid because family was revoked
        r_me_after_reuse = await client.get("/api/v1/auth/me", cookies={ACCESS_COOKIE: new_access})
        assert r_me_after_reuse.status_code == 401

        # Fresh login + logout invalidates session
        r_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "owner@devsecops.example.com", "password": "SuperStrongPass!2026"},
        )
        assert r_login.status_code == 200
        access_before_logout = r_login.cookies.get(ACCESS_COOKIE)
        r_out = await client.post("/api/v1/auth/logout")
        assert r_out.status_code == 200
        r_me_dead = await client.get("/api/v1/auth/me", cookies={ACCESS_COOKIE: access_before_logout})
        assert r_me_dead.status_code == 401


@pytest.mark.asyncio
async def test_workspace_isolation_and_auditor_rbac_403():
    # DB-backed findings live in the default test workspace; tenant B owns none.
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_workspace(session, WS_OTHER, slug="ws-other")
        await seed_realistic_findings(session, DEFAULT_TEST_WS_ID)
        await session.commit()

    ws_a_owner = seed_owner_session(
        auth_store, email="a@sec.local", workspace_id=DEFAULT_TEST_WS_ID, role="owner"
    )
    ws_b_owner = seed_owner_session(
        auth_store, email="b@sec.local", workspace_id=WS_OTHER, role="owner"
    )
    ws_a_auditor = seed_owner_session(
        auth_store, email="aud@sec.local", workspace_id=DEFAULT_TEST_WS_ID, role="auditor"
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Workspace A sees seeded findings
        ra = await client.get("/api/v1/findings", cookies=ws_a_owner)
        assert ra.status_code == 200 and ra.json()["total"] >= 5

        # Workspace B cannot see Workspace A findings (isolation + 404 anti-BOLA)
        rb = await client.get("/api/v1/findings", cookies=ws_b_owner)
        assert rb.status_code == 200 and rb.json()["total"] == 0
        rb_detail = await client.get(f"/api/v1/findings/{FND_001}", cookies=ws_b_owner)
        assert rb_detail.status_code == 404

        # Auditor can read findings, but gets 403 on triage and PATCH settings
        r_aud_read = await client.get("/api/v1/findings", cookies=ws_a_auditor)
        assert r_aud_read.status_code == 200
        r_aud_triage = await client.patch(
            f"/api/v1/findings/{FND_001}/triage",
            json={"status": "in_progress"},
            cookies=ws_a_auditor,
        )
        assert r_aud_triage.status_code == 403
        r_aud_settings = await client.patch(
            "/api/v1/settings",
            json={"mode": "team"},
            cookies=ws_a_auditor,
        )
        assert r_aud_settings.status_code == 403


@pytest.mark.asyncio
async def test_profile_update_change_password_and_session_management():
    cookies_1 = seed_owner_session(auth_store, email="prof@sec.local", workspace_id="ws_default", role="owner")
    cookies_2 = seed_owner_session(auth_store, email="prof@sec.local", workspace_id="ws_default", role="owner")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r_prof = await client.patch("/api/v1/profile", json={"full_name": "Updated Name"}, cookies=cookies_1)
        assert r_prof.status_code == 200 and r_prof.json()["full_name"] == "Updated Name"

        r_ses = await client.get("/api/v1/profile/sessions", cookies=cookies_1)
        assert r_ses.status_code == 200 and len(r_ses.json()["items"]) == 2
        assert sum(1 for s in r_ses.json()["items"] if s["is_current"]) == 1

        # Change password revokes other device session (cookies_2)
        r_pw = await client.post(
            "/api/v1/profile/change-password",
            json={"current_password": "StrongPass!2026#Sec", "new_password": "NewerStrongPass!2026"},
            cookies=cookies_1,
        )
        assert r_pw.status_code == 200 and r_pw.json()["revoked_other_sessions"] == 1
        assert (await client.get("/api/v1/auth/me", cookies=cookies_2)).status_code == 401


@pytest.mark.asyncio
async def test_workspace_config_export_and_import_round_trip(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        created_policy = await client.post(
            "/api/v1/policies", json={"name": "Exportable gate", "fail_closed": True}
        )
        assert created_policy.status_code == 201

        exported = await client.get("/api/v1/config/export")
        assert exported.status_code == 200
        body = exported.json()
        assert body["version"] == 1
        assert any(item["name"] == "Exportable gate" for item in body["policies"])
        assert "webhook_signing_secret_encrypted" not in body["settings"]

        imported = await client.post(
            "/api/v1/config/import",
            json={
                "version": 1,
                "settings": {"default_sla_high_days": 21},
                "policies": [
                    {"name": "Imported gate", "fail_closed": False, "rules_json": {}, "enabled": True}
                ],
                "connectors": [
                    {
                        "provider": "jenkins",
                        "name": "Imported Jenkins",
                        "base_url": "https://jenkins.example.com",
                        "environment": "vps",
                        "priority": 200,
                        "timeout_seconds": 15,
                        "job_name": "devsecops-hub-ci",
                    }
                ],
            },
        )
        assert imported.status_code == 200, imported.text
        result = imported.json()
        assert result["imported"]["policies"] == 1
        assert result["imported"]["connectors"] == 1

        policies = (await client.get("/api/v1/policies")).json()["items"]
        assert any(item["name"] == "Imported gate" for item in policies)
        connectors = (await client.get("/api/v1/connectors")).json()["items"]
        assert any(item["name"] == "Imported Jenkins" for item in connectors)


@pytest.mark.asyncio
async def test_saved_views_support_services_policies_and_supply_chain(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        for scope in ("services", "policies", "supply_chain"):
            created = await client.post(
                "/api/v1/views",
                json={"name": f"My {scope}", "scope": scope, "query": {"q": "prod"}},
            )
            assert created.status_code == 201, created.text
            listed = await client.get(f"/api/v1/views?scope={scope}")
            assert [item["name"] for item in listed.json()["items"]] == [f"My {scope}"]
            deleted = await client.delete(f"/api/v1/views/{created.json()['id']}")
            assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_owner_can_invite_member_by_email(owner_cookies):
    invitee = auth_store.create_user(
        email="teammate@devsecops.local",
        full_name="Teammate",
        password="StrongPass!2026#Sec",
        user_id=str(uuid4()),
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.post(
            "/api/v1/members",
            json={"email": "teammate@devsecops.local", "role": "developer"},
        )
        assert res.status_code == 201, res.text
        assert res.json()["user_id"] == invitee.id
        members = (await client.get("/api/v1/members")).json()["items"]
        assert any(item["user_id"] == invitee.id for item in members)

        unknown = await client.post(
            "/api/v1/members",
            json={"email": "nobody@devsecops.local", "role": "developer"},
        )
        assert unknown.status_code == 404
