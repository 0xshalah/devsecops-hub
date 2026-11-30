"""Tests for triggering a Jenkins build from the dashboard.

`POST /api/v1/connectors/{id}/trigger` is the only endpoint that makes the hub *act on* CI instead of
just recording what CI reported, so it gets the same treatment as the ingest path: permission gate,
tenant scoping, SSRF policy, credential format, upstream error mapping, and an audit trail.
"""

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.main import app
from app.models.domain import AuditLog
from app.services import connectors_service
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import db, make_id, seed_connector, seed_workspace

CONNECTOR_JK = make_id("connector-jk-trigger")
CONNECTOR_GH = make_id("connector-gh-trigger")
OTHER_WS = make_id("ws-trigger-other")
OTHER_CONNECTOR = make_id("connector-jk-other")


def _fake_response(status: int, *, location: str | None = None) -> httpx.Response:
    headers = {"Location": location} if location else {}
    return httpx.Response(status, headers=headers, request=httpx.Request("POST", "http://jenkins"))


@pytest.fixture
def jenkins_ok(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []

    async def _fake(method, url, **kwargs):  # noqa: ANN001, ANN003
        calls.append({"method": method, "url": url, "headers": kwargs.get("headers") or {}})
        return _fake_response(201, location="http://127.0.0.1:8080/queue/item/42/")

    monkeypatch.setattr(connectors_service, "safe_request", _fake)
    return calls


async def _seed(provider: str = "jenkins", *, token: str = "admin:s3cret-token") -> None:
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=CONNECTOR_JK if provider == "jenkins" else CONNECTOR_GH,
            provider=provider,
            name="Jenkins Laptop",
            base_url="http://127.0.0.1:8080",
            api_token=token,
        )
        await session.commit()


async def _allow_private_host(client: httpx.AsyncClient) -> None:
    res = await client.patch(
        "/api/v1/settings", json={"allow_private_connector_hosts": ["127.0.0.1"]}
    )
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_trigger_queues_build_and_writes_audit(owner_cookies, jenkins_ok):
    await _seed()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger",
            json={"job_name": "devsecops-hub-ci"},
        )
        assert res.status_code == 202, res.text
        body = res.json()
        assert body["status"] == "queued"
        assert body["job_name"] == "devsecops-hub-ci"
        assert body["queue_url"].endswith("/queue/item/42/")

    # The job path is built from validated segments, and auth is Basic.
    posts = [call for call in jenkins_ok if call["method"] == "POST"]
    assert posts[0]["url"] == "http://127.0.0.1:8080/job/devsecops-hub-ci/build"
    assert posts[0]["headers"]["Authorization"].startswith("Basic ")

    async with db() as session:
        rows = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                    AuditLog.action == "connector.build_triggered",
                )
            )
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].metadata_json["job_name"] == "devsecops-hub-ci"
        assert rows[0].metadata_json["queued"] is True


@pytest.mark.asyncio
async def test_trigger_uses_stored_job_name_when_body_is_empty(owner_cookies, jenkins_ok):
    await _seed()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)
        patched = await client.patch(
            f"/api/v1/connectors/{CONNECTOR_JK}", json={"job_name": "folder/nightly-scan"}
        )
        assert patched.status_code == 200, patched.text

        res = await client.post(f"/api/v1/connectors/{CONNECTOR_JK}/trigger")
        assert res.status_code == 202, res.text
        assert res.json()["job_name"] == "folder/nightly-scan"

    posts = [call for call in jenkins_ok if call["method"] == "POST"]
    assert posts[-1]["url"].endswith("/job/folder/job/nightly-scan/build")


@pytest.mark.asyncio
async def test_trigger_rejects_path_injection_in_job_name(owner_cookies, jenkins_ok):
    await _seed()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)
        for bad in ["../../script", "ci;rm -rf /", "a" * 130]:
            res = await client.post(
                f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": bad}
            )
            assert res.status_code == 400, (bad, res.text)
    assert [call for call in jenkins_ok if call["method"] == "POST"] == []


@pytest.mark.asyncio
async def test_trigger_falls_back_to_build_with_parameters(owner_cookies, monkeypatch: pytest.MonkeyPatch):
    """Parameterized Jenkins jobs reject /build with 400 "Nothing is submitted"."""
    await _seed()
    seen: list[str] = []

    async def _fake(method, url, **kwargs):  # noqa: ANN001, ANN003
        if method != "POST":
            return _fake_response(404)
        seen.append(url)
        if url.endswith("/build"):
            return httpx.Response(
                400,
                text="<title>Error 400 Nothing is submitted</title>",
                request=httpx.Request("POST", url),
            )
        return _fake_response(201, location="http://127.0.0.1:8080/queue/item/9/")

    monkeypatch.setattr(connectors_service, "safe_request", _fake)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": "devsecops-hub-ci"}
        )
        assert res.status_code == 202, res.text
        assert res.json()["status"] == "queued"

    assert seen == [
        "http://127.0.0.1:8080/job/devsecops-hub-ci/build",
        "http://127.0.0.1:8080/job/devsecops-hub-ci/buildWithParameters",
    ]


@pytest.mark.asyncio
async def test_trigger_requires_jenkins_provider(owner_cookies, jenkins_ok):
    await _seed(provider="github")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_GH}/trigger", json={"job_name": "ci"}
        )
        assert res.status_code == 400
        assert "jenkins" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_trigger_requires_user_colon_token(owner_cookies, jenkins_ok):
    await _seed(token="s3cret-without-username")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": "devsecops-hub-ci"}
        )
        assert res.status_code == 400
        assert "username:apiToken" in res.json()["detail"]
    assert [call for call in jenkins_ok if call["method"] == "POST"] == []


@pytest.mark.asyncio
async def test_trigger_maps_upstream_failures(owner_cookies, monkeypatch: pytest.MonkeyPatch):
    await _seed()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)

        async def _unauthorized(method, url, **kwargs):  # noqa: ANN001, ANN003
            return _fake_response(401)

        monkeypatch.setattr(connectors_service, "safe_request", _unauthorized)
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": "devsecops-hub-ci"}
        )
        assert res.status_code == 502
        assert "credentials" in res.json()["detail"].lower()

        async def _missing(method, url, **kwargs):  # noqa: ANN001, ANN003
            return _fake_response(404)

        monkeypatch.setattr(connectors_service, "safe_request", _missing)
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": "ghost-job"}
        )
        assert res.status_code == 404
        assert "ghost-job" in res.json()["detail"]


@pytest.mark.asyncio
async def test_trigger_is_scoped_to_the_workspace(owner_cookies, jenkins_ok):
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_workspace(session, OTHER_WS)
        await seed_connector(
            session,
            OTHER_WS,
            connector_id=OTHER_CONNECTOR,
            provider="jenkins",
            name="Other tenant Jenkins",
            base_url="http://127.0.0.1:8080",
            api_token="admin:other",
        )
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        await _allow_private_host(client)
        res = await client.post(
            f"/api/v1/connectors/{OTHER_CONNECTOR}/trigger", json={"job_name": "devsecops-hub-ci"}
        )
        assert res.status_code == 404
        assert "not found" in res.json()["detail"].lower()
    assert [call for call in jenkins_ok if call["method"] == "POST"] == []


@pytest.mark.asyncio
async def test_trigger_forbidden_for_developer_role(jenkins_ok):
    await _seed()
    dev_cookies = seed_owner_session(
        auth_mod.auth_store, email="dev-trigger@devsecops.example.com", role="developer"
    )
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=dev_cookies) as client:
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": "devsecops-hub-ci"}
        )
        assert res.status_code == 403
    assert [call for call in jenkins_ok if call["method"] == "POST"] == []


@pytest.mark.asyncio
async def test_trigger_blocks_private_host_outside_the_allowlist(owner_cookies):
    """No monkeypatch here: the real SSRF guard must refuse plain http to a non-allowlisted host."""
    await _seed()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # Allowlist intentionally left empty.
        res = await client.post(
            f"/api/v1/connectors/{CONNECTOR_JK}/trigger", json={"job_name": "devsecops-hub-ci"}
        )
        assert res.status_code in {400, 502}, res.text
        assert "ssrf" in res.json()["detail"].lower() or "blocked" in res.json()["detail"].lower()
