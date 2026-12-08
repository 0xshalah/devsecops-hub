"""R4 tests: Runtime feature flags, deterministic 10% -> 100% canary bucketing, API-level 403 enforcement, and audit."""

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


@pytest.mark.asyncio
async def test_feature_flag_canary_10_to_100_api_enforcement_and_isolation(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    flag_key = "rbvm_v2_scoring"
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # Default fail-closed: unconfigured flag blocks API endpoint with 403
        blocked_default = await client.get(f"/api/v1/platform/feature-flags/{flag_key}/canary-probe")
        assert blocked_default.status_code == 403

        # Enable 10% canary rollout
        put_10 = await client.put(
            f"/api/v1/platform/feature-flags/{flag_key}",
            json={"enabled": True, "rollout_percentage": 10, "description": "10% canary rollout"},
        )
        assert put_10.status_code == 200, put_10.text
        assert put_10.json()["rollout_percentage"] == 10

        admitted: list[str] = []
        denied: list[str] = []
        for idx in range(100):
            subj = f"user-canary-{idx:03d}"
            ev = await client.get(
                f"/api/v1/platform/feature-flags/{flag_key}/evaluate",
                params={"subject_id": subj},
            )
            assert ev.status_code == 200, ev.text
            body = ev.json()
            if body["active"]:
                admitted.append(subj)
            else:
                denied.append(subj)

        # Deterministic ~10% cohort (allow statistical spread for 100 subjects)
        assert 2 <= len(admitted) <= 22, f"Expected ~10% canary cohort, got {len(admitted)}/100"
        assert len(denied) >= 75

        # API-level enforcement: admitted subject gets 200, denied subject gets 403
        ok_probe = await client.get(
            f"/api/v1/platform/feature-flags/{flag_key}/canary-probe",
            params={"subject_id": admitted[0]},
        )
        assert ok_probe.status_code == 200, ok_probe.text
        denied_probe = await client.get(
            f"/api/v1/platform/feature-flags/{flag_key}/canary-probe",
            params={"subject_id": denied[0]},
        )
        assert denied_probe.status_code == 403

        # Promote canary from 10% -> 100%
        put_100 = await client.put(
            f"/api/v1/platform/feature-flags/{flag_key}",
            json={"enabled": True, "rollout_percentage": 100, "description": "Full 100% rollout"},
        )
        assert put_100.status_code == 200
        now_ok = await client.get(
            f"/api/v1/platform/feature-flags/{flag_key}/canary-probe",
            params={"subject_id": denied[0]},
        )
        assert now_ok.status_code == 200

        # Instant kill toggle -> 403 even at rollout_percentage=100
        kill = await client.put(
            f"/api/v1/platform/feature-flags/{flag_key}",
            json={"enabled": False, "rollout_percentage": 100, "description": "Emergency disable"},
        )
        assert kill.status_code == 200
        killed_probe = await client.get(
            f"/api/v1/platform/feature-flags/{flag_key}/canary-probe",
            params={"subject_id": admitted[0]},
        )
        assert killed_probe.status_code == 403

        # Cross-tenant isolation
        factory = get_session_factory()
        async with factory() as db:
            ws_b = Workspace(name="Flag Tenant B", slug="flag-tenant-b-r4")
            db.add(ws_b)
            await db.commit()
            await db.refresh(ws_b)
            ws_b_id = ws_b.id
        cookies_b = seed_owner_session(auth_mod.auth_store, email="flag-b@devsecops.io", workspace_id=ws_b_id)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=cookies_b) as client_b:
            other_list = await client_b.get("/api/v1/platform/feature-flags")
            assert other_list.status_code == 200
            assert other_list.json()["items"] == []

        async with factory() as db:
            actions = list(
                (
                    await db.execute(
                        select(AuditLog.action).where(
                            AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                            AuditLog.resource_type == "feature_flag",
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert actions.count("feature_flag.updated") >= 3
