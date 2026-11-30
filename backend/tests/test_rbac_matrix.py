from uuid import NAMESPACE_DNS, uuid5

import httpx
import pytest
import pytest_asyncio

from app.core.auth import auth_store
from app.core.rbac import ROLE_PERMISSIONS, WorkspaceRole
from app.main import app
from app.routes import settings_connectors as settings_connectors_route
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import (
    FND_001,
    FND_002,
    db,
    seed_connector,
    seed_membership,
    seed_realistic_findings,
    seed_workspace,
    make_id,
)

WS_TENANT_B = str(uuid5(NAMESPACE_DNS, "devsecops-hub.test.ws_tenant_b"))
# Loopback base URL: the SSRF policy rejects it before any network I/O, so the
# health-check route answers deterministically inside the test run.
CONNECTOR_A = make_id("connector.ci_tenant_a")


@pytest.fixture(autouse=True)
def _stub_outbound_threat_intel_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    """Threat-intel sync schedules an outbound feed pull; keep the matrix offline."""

    async def _noop() -> None:
        return None

    monkeypatch.setattr(settings_connectors_route, "_sync_threat_intel_background", _noop)


@pytest_asyncio.fixture
async def rbac_users() -> dict[str, dict[str, str]]:
    cookies = {
        "owner": seed_owner_session(
            auth_store, email="owner@a.local", workspace_id=DEFAULT_TEST_WS_ID, role="owner"
        ),
        "appsec": seed_owner_session(
            auth_store, email="appsec@a.local", workspace_id=DEFAULT_TEST_WS_ID, role="appsec"
        ),
        "developer": seed_owner_session(
            auth_store, email="dev@a.local", workspace_id=DEFAULT_TEST_WS_ID, role="developer"
        ),
        "auditor": seed_owner_session(
            auth_store, email="auditor@a.local", workspace_id=DEFAULT_TEST_WS_ID, role="auditor"
        ),
        "tenant_b": seed_owner_session(
            auth_store, email="owner@b.local", workspace_id=WS_TENANT_B, role="owner"
        ),
    }

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_workspace(session, WS_TENANT_B, slug="ws-tenant-b")
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=CONNECTOR_A,
            provider="jenkins",
            name="Jenkins A",
            base_url="https://127.0.0.1:8443",
        )
        await seed_realistic_findings(session, DEFAULT_TEST_WS_ID)
        await seed_membership(
            session, DEFAULT_TEST_WS_ID, auth_store.users_by_email["owner@a.local"], "owner"
        )
        await session.commit()

    return cookies


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["owner", "appsec", "developer", "auditor"])
async def test_auth_me_exposes_exact_role_permissions(rbac_users, role):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=rbac_users[role]) as client:
        res = await client.get("/api/v1/auth/me")
        assert res.status_code == 200
        expected = sorted(p.value for p in ROLE_PERMISSIONS[WorkspaceRole(role)])
        assert res.json()["permissions"] == expected
        assert res.json()["role"] == role


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "method,path,body,expected_by_role",
    [
        ("GET", "/api/v1/metrics/overview", None, {"owner": 200, "appsec": 200, "developer": 200, "auditor": 200}),
        ("GET", "/api/v1/findings", None, {"owner": 200, "appsec": 200, "developer": 200, "auditor": 200}),
        ("GET", "/api/v1/connectors", None, {"owner": 200, "appsec": 200, "developer": 403, "auditor": 200}),
        ("GET", "/api/v1/settings", None, {"owner": 200, "appsec": 200, "developer": 403, "auditor": 200}),
        ("GET", "/api/v1/members", None, {"owner": 200, "appsec": 200, "developer": 403, "auditor": 200}),
        ("GET", "/api/v1/audit-logs", None, {"owner": 200, "appsec": 200, "developer": 403, "auditor": 200}),
        ("POST", "/api/v1/scan-runs/trigger", {"service_id": "svc_api", "branch": "main"}, {"owner": 202, "appsec": 202, "developer": 202, "auditor": 403}),
        ("POST", "/api/v1/policies", {"name": "Strict Gate"}, {"owner": 201, "appsec": 201, "developer": 403, "auditor": 403}),
        ("POST", "/api/v1/threat-intel/sync", None, {"owner": 202, "appsec": 202, "developer": 403, "auditor": 403}),
        ("POST", f"/api/v1/connectors/{CONNECTOR_A}/test", None, {"owner": 200, "appsec": 200, "developer": 403, "auditor": 403}),
    ],
)
async def test_endpoint_permission_matrix(rbac_users, method, path, body, expected_by_role):
    transport = httpx.ASGITransport(app=app)
    for role, expected in expected_by_role.items():
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=rbac_users[role]) as client:
            res = await client.request(method, path, json=body)
            assert res.status_code == expected, f"{role} {method} {path} -> {res.status_code} != {expected}"


@pytest.mark.asyncio
async def test_segregation_of_duties_for_developer_triage(rbac_users):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=rbac_users["developer"]) as client:
        r_fix = await client.patch(f"/api/v1/findings/{FND_001}/triage", json={"status": "in_progress"})
        assert r_fix.status_code == 200
        r_res = await client.patch(f"/api/v1/findings/{FND_001}/triage", json={"status": "resolved"})
        assert r_res.status_code == 200

        r_fp = await client.patch(
            f"/api/v1/findings/{FND_002}/triage",
            json={"status": "false_positive", "triage_reason": "Dev self-approval attempt"},
        )
        assert r_fp.status_code == 403
        r_ra = await client.patch(
            f"/api/v1/findings/{FND_002}/triage",
            json={"status": "risk_accepted", "triage_reason": "Dev accept attempt", "risk_accepted_until": "2026-12-20T00:00:00Z"},
        )
        assert r_ra.status_code == 403
        assert any(a["action"] == "rbac_denied" for a in auth_store.audit_logs)


@pytest.mark.asyncio
async def test_settings_split_guard_for_appsec_vs_owner(rbac_users):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=rbac_users["appsec"]) as client:
        r_policy = await client.patch("/api/v1/settings", json={"sla_targets_days": {"kev": 5, "P0_CRITICAL": 5}})
        assert r_policy.status_code == 200

        r_ssrf = await client.patch("/api/v1/settings", json={"allow_private_connector_hosts": ["jenkins.internal"]})
        assert r_ssrf.status_code == 403

        r_ret = await client.patch("/api/v1/settings", json={"raw_sarif_retention_days": 365})
        assert r_ret.status_code == 403


@pytest.mark.asyncio
async def test_last_owner_guard_and_cross_tenant_anti_idor(rbac_users):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=rbac_users["owner"]) as client:
        members = (await client.get("/api/v1/members")).json()["items"]
        owner_mem_id = next(m["id"] for m in members if m["role"] == "owner")

        r_demote = await client.patch(f"/api/v1/members/{owner_mem_id}", json={"role": "appsec"})
        assert r_demote.status_code == 409
        r_delete = await client.delete(f"/api/v1/members/{owner_mem_id}")
        assert r_delete.status_code == 409

    # Cross-tenant user gets 404 (not 403) on Tenant A resources
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=rbac_users["tenant_b"]) as client:
        assert (await client.get(f"/api/v1/findings/{FND_001}")).status_code == 404
        assert (await client.post(f"/api/v1/connectors/{CONNECTOR_A}/test")).status_code == 404
        assert (await client.delete(f"/api/v1/connectors/{CONNECTOR_A}")).status_code == 404
