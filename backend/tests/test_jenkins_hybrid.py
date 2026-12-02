"""Hybrid Jenkins routing: target metadata, ordered selection, failover, and honest attempt records."""

from urllib.parse import urlsplit

from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.ssrf import SSRFBlockedError
from app.main import app
from app.models.domain import CIConnection, ServiceCITarget
from app.services import connectors_service, jenkins_health
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import db, make_id, seed_connector, seed_service, seed_workspace

VPS_URL = "http://127.0.0.1:8080"
LAPTOP_URL = "http://127.0.0.1:8081"


def _client(cookies: dict[str, str]) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", cookies=cookies
    )


def _response(status: int, *, location: str | None = None) -> httpx.Response:
    headers = {"Location": location} if location else {}
    return httpx.Response(status, headers=headers, request=httpx.Request("POST", "http://jenkins"))


def _install_fake(monkeypatch: pytest.MonkeyPatch, behaviour) -> list[dict]:
    calls: list[dict] = []

    async def fake(method, url, **kwargs):  # noqa: ANN001, ANN003
        calls.append({"method": method, "url": url, "headers": kwargs.get("headers") or {}})
        if method == "GET":
            return _response(404)
        result = behaviour(url)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(connectors_service, "safe_request", fake)
    return calls


async def _seed_targets(*, bind_to: str | None = None) -> tuple[str, str]:
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        service_id = make_id("svc-hybrid")
        await seed_service(session, DEFAULT_TEST_WS_ID, service_id=service_id, name="payments-api")
        vps_id = make_id("jk-vps")
        laptop_id = make_id("jk-laptop")
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=vps_id,
            name="Jenkins VPS",
            base_url=VPS_URL,
            api_token="admin:token",
            environment="vps",
            priority=10,
            is_default=True,
        )
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=laptop_id,
            name="Jenkins Laptop",
            base_url=LAPTOP_URL,
            api_token="admin:token",
            environment="local",
            priority=50,
        )
        if bind_to == "laptop":
            session.add(
                ServiceCITarget(
                    id=make_id("bind-laptop"),
                    workspace_id=DEFAULT_TEST_WS_ID,
                    service_id=service_id,
                    connector_id=laptop_id,
                    job_name="devsecops-hub-ci",
                    priority=1,
                )
            )
        await session.commit()
    return service_id, laptop_id


async def _allow_private(client: httpx.AsyncClient) -> None:
    res = await client.patch(
        "/api/v1/settings", json={"allow_private_connector_hosts": ["127.0.0.1"]}
    )
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_hybrid_schema_round_trip():
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        service_id = make_id("svc-ci")
        await seed_service(session, DEFAULT_TEST_WS_ID, service_id=service_id, name="payments-api")
        row = await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=make_id("jk-hybrid-schema"),
            provider="jenkins",
            name="Local",
            base_url="http://127.0.0.1:8080",
            environment="local",
            priority=5,
            is_default=True,
            timeout_seconds=7,
        )
        session.add(
            ServiceCITarget(
                id=make_id("svc-ci-target"),
                workspace_id=DEFAULT_TEST_WS_ID,
                service_id=service_id,
                connector_id=row.id,
                job_name="devsecops-hub-ci",
                priority=1,
            )
        )
        await session.commit()

        loaded = await session.get(CIConnection, row.id)
        assert loaded is not None
        assert loaded.environment == "local"
        assert loaded.priority == 5
        assert loaded.is_default is True
        assert loaded.timeout_seconds == 7

        binding = (
            await session.execute(
                ServiceCITarget.__table__.select().where(
                    ServiceCITarget.service_id == service_id
                )
            )
        ).first()
        assert binding is not None
        assert binding.job_name == "devsecops-hub-ci"


@pytest.mark.asyncio
async def test_resolver_prefers_binding_over_default(owner_cookies):
    service_id, laptop_id = await _seed_targets(bind_to="laptop")
    async with _client(owner_cookies) as client:
        res = await client.get(f"/api/v1/ci/targets?service_id={service_id}")
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["connector_id"] == laptop_id
    assert items[0]["source"] == "service_binding"
    assert items[0]["eligible"] is True


@pytest.mark.asyncio
async def test_failover_tries_default_then_backup(owner_cookies, monkeypatch):
    service_id, laptop_id = await _seed_targets()
    calls = _install_fake(
        monkeypatch,
        lambda url: _response(201, location="http://127.0.0.1:8081/queue/item/9/")
        if urlsplit(url).port == 8081
        else _response(502),
    )
    async with _client(owner_cookies) as client:
        await _allow_private(client)
        res = await client.post("/api/v1/ci/trigger", json={"service_id": service_id})

    assert res.status_code == 202, res.text
    body = res.json()
    assert body["status"] == "queued"
    assert body["connector_id"] == laptop_id
    assert [item["status"] for item in body["attempts"]] == ["failed", "queued"]
    assert len([call for call in calls if call["method"] == "POST"]) == 2
    posts = [call["url"] for call in calls if call["method"] == "POST"]
    assert posts[0].startswith(VPS_URL)
    assert posts[1].startswith(LAPTOP_URL)


@pytest.mark.asyncio
async def test_timeout_is_unknown_and_not_retried(owner_cookies, monkeypatch):
    service_id, _ = await _seed_targets()
    calls = _install_fake(
        monkeypatch,
        lambda url: httpx.ReadTimeout("timed out"),
    )
    async with _client(owner_cookies) as client:
        await _allow_private(client)
        res = await client.post("/api/v1/ci/trigger", json={"service_id": service_id})

    assert res.status_code == 502, res.text
    body = res.json()
    assert body["status"] == "unknown"
    assert len(body["attempts"]) == 1
    assert body["attempts"][0]["status"] == "unknown"
    assert len([call for call in calls if call["method"] == "POST"]) == 1


@pytest.mark.asyncio
async def test_ssrf_blocked_target_is_reported_then_next_is_tried(owner_cookies, monkeypatch):
    service_id, _ = await _seed_targets()

    async def fake(method, url, **kwargs):  # noqa: ANN001, ANN003
        if method == "GET":
            return _response(404)
        if ":8080" in url:
            raise SSRFBlockedError("blocked")
        return _response(201, location="http://127.0.0.1:8081/queue/item/10/")

    monkeypatch.setattr(connectors_service, "safe_request", fake)
    async with _client(owner_cookies) as client:
        res = await client.post("/api/v1/ci/trigger", json={"service_id": service_id})

    assert res.status_code == 202, res.text
    assert res.json()["attempts"][0]["status"] == "blocked"
    assert res.json()["status"] == "queued"


@pytest.mark.asyncio
async def test_parameters_reach_build_with_parameters(owner_cookies, monkeypatch):
    service_id, _ = await _seed_targets(bind_to="laptop")
    calls = _install_fake(
        monkeypatch,
        lambda url: _response(201, location="http://127.0.0.1:8081/queue/item/11/"),
    )
    async with _client(owner_cookies) as client:
        await _allow_private(client)
        res = await client.post(
            "/api/v1/ci/trigger",
            json={"service_id": service_id, "parameters": {"SERVICE_NAME": "payments-api"}},
        )

    assert res.status_code == 202, res.text
    posts = [call["url"] for call in calls if call["method"] == "POST"]
    assert posts == [
        f"{LAPTOP_URL}/job/devsecops-hub-ci/buildWithParameters?SERVICE_NAME=payments-api"
    ]


@pytest.mark.asyncio
async def test_developer_can_trigger_a_service_scan_but_not_an_arbitrary_job(monkeypatch):
    service_id, _ = await _seed_targets()
    _install_fake(
        monkeypatch, lambda url: _response(201, location="http://127.0.0.1:8080/queue/item/12/")
    )
    developer = seed_owner_session(auth_mod.auth_store, email="hybrid-dev@a.local", role="developer")

    async with _client(developer) as client:
        allowed = await client.post("/api/v1/ci/trigger", json={"service_id": service_id})
        assert allowed.status_code == 202, allowed.text
        denied = await client.post("/api/v1/ci/trigger", json={"job_name": "devsecops-hub-ci"})
        assert denied.status_code == 403
        denied_explicit = await client.post(
            "/api/v1/ci/trigger",
            json={"service_id": service_id, "connector_id": "anything", "strategy": "explicit"},
        )
        assert denied_explicit.status_code == 403
        denied_param = await client.post(
            "/api/v1/ci/trigger",
            json={"service_id": service_id, "parameters": {"SERVICE_NAME": "another-service"}},
        )
        assert denied_param.status_code == 403


@pytest.mark.asyncio
async def test_binding_to_deleted_connector_falls_back(owner_cookies):
    service_id, laptop_id = await _seed_targets(bind_to="laptop")
    async with _client(owner_cookies) as client:
        deleted = await client.delete(f"/api/v1/connectors/{laptop_id}")
        assert deleted.status_code == 200, deleted.text
        res = await client.get(f"/api/v1/ci/targets?service_id={service_id}")

    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["source"] == "default"
    assert items[0]["is_default"] is True


@pytest.mark.asyncio
async def test_only_one_default_connector_per_workspace(owner_cookies):
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
    async with _client(owner_cookies) as client:
        first = await client.post(
            "/api/v1/connectors",
            json={
                "provider": "jenkins",
                "name": "First",
                "base_url": VPS_URL,
                "api_token": "admin:token",
                "is_default": True,
            },
        )
        assert first.status_code == 201, first.text
        second = await client.post(
            "/api/v1/connectors",
            json={
                "provider": "jenkins",
                "name": "Second",
                "base_url": LAPTOP_URL,
                "api_token": "admin:token",
                "is_default": True,
            },
        )
        assert second.status_code == 201, second.text

    async with db() as session:
        rows = (
            await session.execute(
                select(CIConnection).where(CIConnection.workspace_id == DEFAULT_TEST_WS_ID)
            )
        ).scalars().all()
    defaults = [row.id for row in rows if row.is_default]
    assert defaults == [second.json()["id"]]


@pytest.mark.asyncio
async def test_health_probe_marks_healthy_then_auth_error(monkeypatch):
    await _seed_targets()
    async def _healthy(*args, **kwargs):  # noqa: ANN001, ANN003
        return _response(200)

    monkeypatch.setattr(jenkins_health, "safe_request", _healthy)
    async with db() as session:
        first = await jenkins_health.probe_workspace_jenkins(session, DEFAULT_TEST_WS_ID)
    assert first["probed"] == 2

    async with db() as session:
        rows = (
            await session.execute(
                select(CIConnection).where(CIConnection.workspace_id == DEFAULT_TEST_WS_ID)
            )
        ).scalars().all()
    assert {row.last_health_status for row in rows} == {"healthy"}

    async def _unauthorized(*args, **kwargs):  # noqa: ANN001, ANN003
        return _response(401)

    monkeypatch.setattr(jenkins_health, "safe_request", _unauthorized)
    async with db() as session:
        await jenkins_health.probe_workspace_jenkins(session, DEFAULT_TEST_WS_ID)
    async with db() as session:
        rows = (
            await session.execute(
                select(CIConnection).where(CIConnection.workspace_id == DEFAULT_TEST_WS_ID)
            )
        ).scalars().all()
    assert {row.last_health_status for row in rows} == {"auth_error"}
    assert all(row.last_health_checked_at is not None for row in rows)


@pytest.mark.asyncio
async def test_resolver_skips_fresh_auth_error(owner_cookies):
    service_id, laptop_id = await _seed_targets()
    now = datetime.now(timezone.utc)
    async with db() as session:
        vps = (
            await session.execute(
                select(CIConnection).where(CIConnection.environment == "vps")
            )
        ).scalar_one()
        vps.last_health_status = "auth_error"
        vps.last_health_checked_at = now
        await session.commit()

    async with _client(owner_cookies) as client:
        res = await client.get(f"/api/v1/ci/targets?service_id={service_id}")
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert items[0]["eligible"] is False
    assert "auth_error" in (items[0]["reason"] or "")
    assert items[1]["connector_id"] == laptop_id
    assert items[1]["eligible"] is True
