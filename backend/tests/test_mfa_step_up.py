"""I2 tests: TOTP MFA enrollment, login challenge, one-time recovery codes, and step-up for purge/role change."""

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, Finding, Service, WorkspaceMembership
from app.services.mfa_service import totp_code
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_mfa_enroll_login_challenge_recovery_code_once_and_step_up():
    owner_cookies = seed_owner_session(
        auth_mod.auth_store, email="mfa-owner@devsecops.io", workspace_id=DEFAULT_TEST_WS_ID, role="owner"
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # 1. Enroll MFA
        enroll = await client.post("/api/v1/auth/mfa/enroll")
        assert enroll.status_code == 200, enroll.text
        enroll_data = enroll.json()
        secret = enroll_data["secret"]
        recovery_codes = enroll_data["recovery_codes"]
        assert len(recovery_codes) == 8
        assert enroll_data["otpauth_uri"].startswith("otpauth://totp/")

        # Reject invalid TOTP code on activation
        bad_verify = await client.post("/api/v1/auth/mfa/verify", json={"code": "000000"})
        assert bad_verify.status_code == 400

        # Activate MFA with valid TOTP
        valid_code = totp_code(secret)
        activated = await client.post("/api/v1/auth/mfa/verify", json={"code": valid_code})
        assert activated.status_code == 200, activated.text
        assert activated.json()["enabled"] is True

        # 2. Seed a finding & archive it, plus another member, to test step-up on purge & role change
        svc = await client.post("/api/v1/services", json={"name": "mfa-purge-svc"})
        assert svc.status_code == 201, svc.text
        svc_id = svc.json()["id"]
        arch = await client.post("/api/v1/records/bulk-archive", json={"type": "service", "ids": [svc_id]})
        assert arch.status_code == 200

        # Add a developer member (via owner_cookies)
        seed_owner_session(
            auth_mod.auth_store,
            email="dev-mfa@devsecops.local",
            workspace_id=DEFAULT_TEST_WS_ID,
            role="developer",
        )
        added = await client.post("/api/v1/members", json={"email": "dev-mfa@devsecops.local", "role": "developer"})
        assert added.status_code == 201, added.text
        member_id = added.json()["id"]

        # Purge WITHOUT step-up must be blocked (403 + X-Step-Up-Required)
        blocked_purge = await client.post(
            "/api/v1/records/bulk-purge",
            json={"type": "service", "ids": [svc_id], "force": True},
        )
        assert blocked_purge.status_code == 403, blocked_purge.text
        assert blocked_purge.headers.get("x-step-up-required") == "true"

        # Role change WITHOUT step-up must be blocked (403 + X-Step-Up-Required)
        blocked_role = await client.patch(f"/api/v1/members/{member_id}", json={"role": "appsec"})
        assert blocked_role.status_code == 403, blocked_role.text
        assert blocked_role.headers.get("x-step-up-required") == "true"

        # Complete step-up using a one-time recovery code
        first_recovery = recovery_codes[0]
        step_up = await client.post("/api/v1/auth/mfa/step-up", json={"code": first_recovery})
        assert step_up.status_code == 200, step_up.text
        step_token = step_up.json()["step_up_token"]

        # Reusing the SAME recovery code must fail (401)
        reused = await client.post("/api/v1/auth/mfa/step-up", json={"code": first_recovery})
        assert reused.status_code == 401

        # With valid step-up token, both role change and purge succeed
        ok_role = await client.patch(
            f"/api/v1/members/{member_id}",
            json={"role": "appsec"},
            headers={"X-Step-Up-Token": step_token},
        )
        assert ok_role.status_code == 200, ok_role.text
        assert ok_role.json()["role"] == "appsec"

        ok_purge = await client.post(
            "/api/v1/records/bulk-purge",
            json={"type": "service", "ids": [svc_id], "force": True},
            headers={"X-Step-Up-Token": step_token},
        )
        assert ok_purge.status_code == 200, ok_purge.text
        assert ok_purge.json()["count"] == 1

    # 3. Fresh login with password only must challenge for MFA (no auth cookies set)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as anon:
        login_resp = await anon.post(
            "/api/v1/auth/login",
            json={"email": "mfa-owner@devsecops.io", "password": "StrongPass!2026#Sec"},
        )
        assert login_resp.status_code == 200, login_resp.text
        login_body = login_resp.json()
        assert login_body["mfa_required"] is True
        challenge_token = login_body["challenge_token"]
        assert "dsh_access" not in anon.cookies

        # Invalid code fails
        bad_finish = await anon.post(
            "/api/v1/auth/mfa/login-verify",
            json={"challenge_token": challenge_token, "code": "999999"},
        )
        assert bad_finish.status_code == 401

        # Replaying the exact same TOTP code used at activation fails (anti-replay)
        replay_totp = await anon.post(
            "/api/v1/auth/mfa/login-verify",
            json={"challenge_token": challenge_token, "code": valid_code},
        )
        assert replay_totp.status_code == 401

        # Second one-time recovery code completes login and sets cookies
        second_recovery = recovery_codes[1]
        ok_finish = await anon.post(
            "/api/v1/auth/mfa/login-verify",
            json={"challenge_token": challenge_token, "code": second_recovery},
        )
        assert ok_finish.status_code == 200, ok_finish.text
        assert ok_finish.json()["user"]["email"] == "mfa-owner@devsecops.io"
        assert "dsh_access" in anon.cookies

        # Status confirms 2 recovery codes were consumed (6 left)
        status = await anon.get("/api/v1/auth/mfa/status")
        assert status.status_code == 200
        assert status.json()["enabled"] is True
        assert status.json()["remaining_recovery_codes"] == 6

        # Disable MFA with a third recovery code
        disabled = await anon.post("/api/v1/auth/mfa/disable", json={"code": recovery_codes[2]})
        assert disabled.status_code == 200
        assert disabled.json()["enabled"] is False

    # Verify audit trail
    factory = get_session_factory()
    async with factory() as db:
        actions = set(
            (await db.execute(select(AuditLog.action).where(AuditLog.workspace_id == DEFAULT_TEST_WS_ID)))
            .scalars()
            .all()
        )
        assert {"mfa.enrolled", "mfa.enabled", "mfa.step_up_verified"} <= actions
