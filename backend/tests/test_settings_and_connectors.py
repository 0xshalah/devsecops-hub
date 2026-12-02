import asyncio

import httpx
import pytest
from sqlalchemy import func, select

from app.main import app
from app.models.domain import AuditLog, CIConnection, ScanRun
from app.routes import settings_connectors as settings_connectors_route
from app.services import connectors_service, notification_service
from app.services.settings_service import run_connector_health_check
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import (
    db,
    seed_connector,
    seed_notification_channel,
    seed_workspace,
    make_id,
)

CONNECTOR_JK1 = make_id("connector.ci_jk1")
CHANNEL_SLACK = make_id("notifier.ntf_slack")


class _SlowConnector:
    async def test_connection(self) -> bool:
        await asyncio.sleep(0.2)
        return True


class _FailingSecretConnector:
    async def test_connection(self) -> bool:
        raise RuntimeError("Bearer super_secret_token_should_never_leak")


class _RecordingNotifier:
    """Stands in for the outbound Slack/Discord notifier at the network boundary."""

    def __init__(self) -> None:
        self.sent: list = []

    async def send(self, event, timeout: float = 5.0) -> bool:
        self.sent.append(event)
        return True


@pytest.fixture(autouse=True)
def _stub_outbound_threat_intel_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    """Threat-intel sync schedules an outbound feed pull; keep the suite offline."""

    async def _noop() -> None:
        return None

    monkeypatch.setattr(settings_connectors_route, "_sync_threat_intel_background", _noop)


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

    # Exactly one append-only audit row, and the ciphertext/plaintext secret never leaks into it.
    async with db() as session:
        logs = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                    AuditLog.action == "settings.updated",
                )
            )
        ).scalars().all()
    assert len(logs) == 1
    assert logs[0].resource_type == "workspace_settings"
    assert raw_secret not in str(logs[0].metadata_json)
    assert "webhook_signing_secret" in logs[0].metadata_json["changed_fields"]


@pytest.mark.asyncio
async def test_connector_health_timeout_and_sanitized_errors():
    status, err = await run_connector_health_check(_SlowConnector(), timeout_seconds=0.02)
    assert status == "unreachable" and "timed out" in (err or "").lower()

    status2, err2 = await run_connector_health_check(_FailingSecretConnector(), timeout_seconds=1.0)
    assert status2 == "degraded"
    assert "super_secret_token" not in (err2 or "")


@pytest.mark.asyncio
async def test_connector_probe_rejects_bad_jenkins_credentials(owner_cookies):
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.post(
            "/api/v1/connectors/probe",
            json={
                "provider": "jenkins",
                "base_url": "https://jenkins.example.com",
                "api_token": "token-without-username",
                "include_jobs": True,
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["health_status"] == "auth_error"
        assert "username:apiToken" in body["error"]
        assert body["jobs"] == []

        blocked = await client.post(
            "/api/v1/connectors/probe",
            json={"provider": "jenkins", "base_url": "http://127.0.0.1:8080"},
        )
        assert blocked.status_code == 200
        assert blocked.json()["health_status"] in {"unreachable", "degraded"}


@pytest.mark.asyncio
async def test_connector_sync_cooldown_is_enforced_and_read_only(
    owner_cookies,
    monkeypatch: pytest.MonkeyPatch,
):
    notifier = _RecordingNotifier()
    monkeypatch.setattr(
        notification_service, "build_notifier", lambda channel, *, resolver=None: notifier
    )

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=CONNECTOR_JK1,
            provider="jenkins",
            name="Jenkins Prod",
            base_url="https://127.0.0.1:8443",
        )
        await seed_notification_channel(
            session, DEFAULT_TEST_WS_ID, channel_id=CHANNEL_SLACK, provider="slack"
        )
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        r1 = await client.post(f"/api/v1/connectors/{CONNECTOR_JK1}/sync")
        assert r1.status_code == 202
        assert r1.json()["mode"] == "read_only_metadata_sync"

        r2 = await client.post(f"/api/v1/connectors/{CONNECTOR_JK1}/sync")
        assert r2.status_code == 429
        assert int(r2.headers["Retry-After"]) > 0

        r_ti = await client.post("/api/v1/threat-intel/sync")
        assert r_ti.status_code == 202

        r_ntf = await client.post(f"/api/v1/notifiers/{CHANNEL_SLACK}/test-alert")
        assert r_ntf.status_code == 200
        assert r_ntf.json()["ok"] is True
        assert len(notifier.sent) == 1
        assert notifier.sent[0].event_type == "test_alert"

    # Read-only contract: a sync never dispatches a CI build or creates a scan run,
    # it only stamps connector metadata and logs the request mode.
    async with db() as session:
        scan_runs = int(
            (
                await session.execute(
                    select(func.count(ScanRun.id)).where(ScanRun.workspace_id == DEFAULT_TEST_WS_ID)
                )
            ).scalar()
            or 0
        )
        connector = await session.get(CIConnection, CONNECTOR_JK1)
        sync_logs = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                    AuditLog.action == "connector.sync_requested",
                )
            )
        ).scalars().all()

    assert scan_runs == 0
    assert connector is not None
    assert connector.last_sync_requested_at is not None
    assert connector.last_sync_at is not None  # metadata backfill only
    assert len(sync_logs) == 1
    assert sync_logs[0].metadata_json["mode"] == "read_only_metadata_sync"
