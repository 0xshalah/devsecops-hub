import asyncio

import httpx
import pytest

from app.main import app
from app.routes import settings_connectors as sc
from app.services.settings_service import ConnectorRecord, WorkspaceState, run_connector_health_check


class _SlowConnector:
    async def test_connection(self) -> bool:
        await asyncio.sleep(0.2)
        return True


class _FailingSecretConnector:
    async def test_connection(self) -> bool:
        raise RuntimeError("Bearer super_secret_token_should_never_leak")


class _ReadOnlyTrackerConnector:
    def __init__(self) -> None:
        self.triggered = False

    async def test_connection(self) -> bool:
        return True

    async def trigger_run(self, *_args, **_kwargs):
        self.triggered = True
        raise AssertionError("sync must never trigger CI builds")


class _FakeNotifier:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_alert(self, payload: dict) -> bool:
        self.sent.append(payload)
        return True


@pytest.fixture(autouse=True)
def _reset_state():
    sc.state = WorkspaceState()
    yield


@pytest.mark.asyncio
async def test_settings_patch_masks_secret_audits_and_blocks_metadata_cidr(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        bad = await client.patch("/api/v1/settings", json={"allow_private_connector_hosts": ["169.254.0.0/16"]})
        assert bad.status_code == 422

        raw_secret = "demo_webhook_signing_value_123456"  # gitleaks:allow
        ok = await client.patch(
            "/api/v1/settings",
            json={
                "mode": "team",
                "raw_sarif_retention_days": 180,
                "allow_private_connector_hosts": ["jenkins.internal", "10.10.0.0/16"],
                "webhook_signing_secret": raw_secret,
            },
        )
        assert ok.status_code == 200
        data = ok.json()
        assert data["mode"] == "team"
        assert data["encryption_key_version"] == "v1"
        assert raw_secret not in str(data)
        assert data["webhook_signing_secret_masked"].endswith("3456")
        assert len(sc.state.audit_logs) == 1
        assert sc.state.audit_logs[0]["action"] == "settings.updated"


@pytest.mark.asyncio
async def test_connector_health_timeout_and_sanitized_errors():
    status, err = await run_connector_health_check(_SlowConnector(), timeout_seconds=0.02)
    assert status == "unreachable" and "timed out" in (err or "").lower()

    status2, err2 = await run_connector_health_check(_FailingSecretConnector(), timeout_seconds=1.0)
    assert status2 == "degraded"
    assert "super_secret_token" not in (err2 or "")


@pytest.mark.asyncio
async def test_connector_sync_cooldown_is_enforced_and_read_only(owner_cookies):
    tracker = _ReadOnlyTrackerConnector()
    sc.state.connectors["ci_jk1"] = ConnectorRecord(
        id="ci_jk1", workspace_id="ws_default", provider="jenkins", name="Jenkins Prod", base_url="https://ci.local", client=tracker
    )
    sc.state.notifiers["ntf_slack"] = _FakeNotifier()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        r1 = await client.post("/api/v1/connectors/ci_jk1/sync")
        assert r1.status_code == 202
        assert r1.json()["mode"] == "read_only_metadata_sync"
        assert tracker.triggered is False

        r2 = await client.post("/api/v1/connectors/ci_jk1/sync")
        assert r2.status_code == 429
        assert int(r2.headers["Retry-After"]) > 0

        r_ti = await client.post("/api/v1/threat-intel/sync")
        assert r_ti.status_code == 202

        r_ntf = await client.post("/api/v1/notifiers/ntf_slack/test-alert")
        assert r_ntf.status_code == 200 and r_ntf.json()["delivered"] is True
