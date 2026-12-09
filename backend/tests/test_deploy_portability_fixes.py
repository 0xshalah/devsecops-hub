"""Regression tests for LAN/self-hosted deployment fixes (allowlist merge, Jenkins probe, SSRF 303, local storage)."""

from pathlib import Path
import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.ssrf import SSRFBlockedError, safe_request, validate_jenkins_queue_redirect
from app.main import app
from app.models.domain import CIConnection
from app.services import connectors_service, jenkins_health
from app.services.native_pg_auth import maybe_seed_demo_jenkins_connector
from app.services.storage_service import LocalFilesystemStorageAdapter, StorageError
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, make_id, seed_connector, seed_workspace


def _resp(status: int, *, location: str | None = None) -> httpx.Response:
    headers = {"Location": location} if location else {}
    return httpx.Response(status, headers=headers, request=httpx.Request("POST", "http://jenkins:8080"))


def test_validate_jenkins_queue_redirect_strict_same_origin():
    assert (
        validate_jenkins_queue_redirect("http://jenkins:8080", "http://jenkins:8080/queue/item/42/")
        == "http://jenkins:8080/queue/item/42/"
    )
    assert (
        validate_jenkins_queue_redirect("http://jenkins:8080", "/queue/item/7/")
        == "http://jenkins:8080/queue/item/7/"
    )
    assert validate_jenkins_queue_redirect("http://jenkins:8080", "http://169.254.169.254/queue/item/1/") is None
    assert validate_jenkins_queue_redirect("http://jenkins:8080", "http://jenkins:9090/queue/item/1/") is None
    assert validate_jenkins_queue_redirect("http://jenkins:8080", "http://jenkins:8080/login") is None
    assert validate_jenkins_queue_redirect("http://jenkins:8080", "") is None


@pytest.mark.asyncio
async def test_trigger_accepts_same_host_303_queue_and_blocks_cross_host_303(owner_cookies, monkeypatch):
    conn_id = make_id("jk-303")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="Local Demo Jenkins",
            base_url="http://jenkins:8080",
            api_token="admin:demo-token",
        )
        await session.commit()

    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins,127.0.0.1")

    async def fake_same_host_303(method, url, **kwargs):  # noqa: ANN001, ANN003
        if method == "GET":
            return _resp(404)
        assert kwargs.get("allow_3xx_response") is True
        return _resp(303, location="http://jenkins:8080/queue/item/101/")

    monkeypatch.setattr(connectors_service, "safe_request", fake_same_host_303)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        ok = await client.post(f"/api/v1/connectors/{conn_id}/trigger", json={"job_name": "devsecops-hub-ci"})
        assert ok.status_code == 202, ok.text
        assert ok.json()["status"] == "queued"
        assert ok.json()["queue_url"] == "http://jenkins:8080/queue/item/101/"

    async def fake_evil_303(method, url, **kwargs):  # noqa: ANN001, ANN003
        if method == "GET":
            return _resp(404)
        return _resp(303, location="http://169.254.169.254/latest/meta-data/")

    monkeypatch.setattr(connectors_service, "safe_request", fake_evil_303)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        blocked = await client.post(f"/api/v1/connectors/{conn_id}/trigger", json={"job_name": "devsecops-hub-ci"})
        assert blocked.status_code == 400, blocked.text
        assert "ssrf" in blocked.json()["detail"].lower()


@pytest.mark.asyncio
async def test_jenkins_health_probe_merges_env_allowlist_and_sends_basic_auth(owner_cookies, monkeypatch):
    conn_id = make_id("jk-probe-auth")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="Local Demo Jenkins",
            base_url="http://jenkins:8080",
            api_token="admin:demo-token",
        )
        await session.commit()

    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins")
    seen: list[dict] = []

    async def fake_probe(method, url, **kwargs):  # noqa: ANN001, ANN003
        seen.append({"method": method, "url": url, **kwargs})
        return _resp(200)

    monkeypatch.setattr(connectors_service, "safe_request", fake_probe)
    monkeypatch.setattr(jenkins_health, "safe_request", fake_probe)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.post(f"/api/v1/connectors/{conn_id}/test")
        assert res.status_code == 200, res.text
        assert res.json()["health_status"] == "healthy"

    async with db() as session:
        await jenkins_health.probe_workspace_jenkins(session, DEFAULT_TEST_WS_ID)

    assert len(seen) >= 2
    for call in seen:
        assert call["url"] == "http://jenkins:8080/api/json?tree=mode"
        assert call["allow_http"] is True
        assert "jenkins" in call["allow_private_hosts"]
        assert call["headers"]["Authorization"].startswith("Basic ")


@pytest.mark.asyncio
async def test_safe_request_default_still_blocks_303():
    transport = httpx.MockTransport(
        lambda request: httpx.Response(303, headers={"Location": "http://127.0.0.1:8080/queue/item/1/"})
    )
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        with pytest.raises(SSRFBlockedError):
            await safe_request(
                "POST",
                "http://127.0.0.1:8080/job/ci/build",
                allow_private_hosts=["127.0.0.1"],
                allow_http=True,
                client=client,
            )


@pytest.mark.asyncio
async def test_local_filesystem_storage_adapter_roundtrip_and_traversal(tmp_path: Path):
    adapter = LocalFilesystemStorageAdapter(root_dir=str(tmp_path), bucket="sarif-archives")
    payload = b"\x1f\x8b\x08sample-sarif"
    await adapter.upload_bytes(bucket="sarif-archives", key="ws1/svc1/run1/semgrep.sarif.gz", data=payload)
    got = await adapter.download_bytes(bucket="sarif-archives", key="ws1/svc1/run1/semgrep.sarif.gz")
    assert got == payload
    await adapter.delete_object(bucket="sarif-archives", key="ws1/svc1/run1/semgrep.sarif.gz")
    with pytest.raises(StorageError):
        await adapter.download_bytes(bucket="sarif-archives", key="ws1/svc1/run1/semgrep.sarif.gz")


@pytest.mark.asyncio
async def test_demo_jenkins_connector_seed_is_idempotent(monkeypatch):
    monkeypatch.setattr(settings, "demo_jenkins_url", "http://jenkins:8080")
    monkeypatch.setattr(settings, "demo_jenkins_credentials", "admin:devsecops-local-demo")
    monkeypatch.setattr(settings, "demo_jenkins_job", "devsecops-hub-ci")

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        first = await maybe_seed_demo_jenkins_connector(session, DEFAULT_TEST_WS_ID)
        await session.commit()
        second = await maybe_seed_demo_jenkins_connector(session, DEFAULT_TEST_WS_ID)
        await session.commit()

        rows = (
            await session.execute(
                select(CIConnection).where(
                    CIConnection.workspace_id == DEFAULT_TEST_WS_ID,
                    CIConnection.provider == "jenkins",
                )
            )
        ).scalars().all()

    assert first is True
    assert second is False
    assert len(rows) == 1
    assert rows[0].base_url == "http://jenkins:8080"
    assert rows[0].config_json["job_name"] == "devsecops-hub-ci"
