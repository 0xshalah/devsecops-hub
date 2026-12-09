"""Phase B2 API tests: CI builds list, detail, log paging/download, stop/cancel, artifacts, and RBAC/tenant 404."""

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.config import settings
from app.main import app
from app.models.domain import AuditLog, CIBuild, CIBuildArtifact, CIBuildLogChunk
from app.routes import ci_builds as ci_builds_route
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import db, make_id, seed_connector, seed_service, seed_workspace

OTHER_WS = make_id("ws-builds-other")


def _client(cookies: dict[str, str]) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", cookies=cookies
    )


async def _seed_build_fixture(*, status: str = "running", workspace_id: str = DEFAULT_TEST_WS_ID) -> dict[str, str]:
    svc_id = make_id(f"svc-{workspace_id}-{status}")
    conn_id = make_id(f"conn-{workspace_id}-{status}")
    build_id = make_id(f"bld-{workspace_id}-{status}")
    art_id = make_id(f"art-{workspace_id}-{status}")
    async with db() as session:
        await seed_workspace(session, workspace_id)
        await seed_service(session, workspace_id, service_id=svc_id, name="payments-api")
        await seed_connector(
            session,
            workspace_id,
            connector_id=conn_id,
            provider="jenkins",
            name="Local Demo Jenkins",
            base_url="http://jenkins.local:8080",
            api_token="admin:supersecret-demo",
        )
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=workspace_id,
                service_id=svc_id,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                branch="main",
                commit_sha="2664cd618a9c",
                queue_id="77",
                queue_url="http://jenkins.local:8080/queue/item/77/",
                build_number=42 if status != "queued" else None,
                build_url="http://jenkins.local:8080/job/devsecops-hub-ci/42/" if status != "queued" else None,
                status=status,
                result="success" if status == "success" else None,
                duration_ms=12500 if status == "success" else None,
                estimated_duration_ms=45000,
                stage_json=[{"id": "1", "order": 1, "name": "Checkout", "parent_name": None, "status": "success", "duration_ms": 1200}],
                wfapi_available=True,
                log_bytes=84,
                triggered_by_email="owner@devsecops.local",
            )
        )
        session.add(
            CIBuildLogChunk(
                id=make_id(f"chk-{build_id}-1"),
                workspace_id=workspace_id,
                build_id=build_id,
                seq=1,
                start_offset=0,
                content="Started build\nAuthorization: Bearer secret_leak_abc123\nDone\n",
            )
        )
        session.add(
            CIBuildArtifact(
                id=art_id,
                workspace_id=workspace_id,
                build_id=build_id,
                file_name="pytest.xml",
                relative_path="backend/build-reports/pytest.xml",
                size_bytes=512,
                content_type="application/xml",
            )
        )
        await session.commit()
    return {"service_id": svc_id, "connector_id": conn_id, "build_id": build_id, "artifact_id": art_id}


@pytest.mark.asyncio
async def test_builds_list_detail_filters_and_never_exposes_jenkins_urls(owner_cookies):
    seeded = await _seed_build_fixture(status="success")
    async with _client(owner_cookies) as client:
        lst = await client.get("/api/v1/ci/builds?status=success&q=devsecops-hub-ci&sort=longest")
        assert lst.status_code == 200, lst.text
        data = lst.json()
        assert data["total"] == 1
        item = data["items"][0]
        assert item["build_number"] == 42
        assert item["service_name"] == "payments-api"
        assert "build_url" not in item
        assert "queue_url" not in item
        assert "jenkins.local" not in lst.text

        detail = await client.get(f"/api/v1/ci/builds/{seeded['build_id']}")
        assert detail.status_code == 200, detail.text
        d_body = detail.json()
        assert d_body["build_number"] == 42
        assert len(d_body["artifacts"]) == 1
        assert "build_url" not in d_body
        assert "queue_url" not in d_body
        assert "jenkins.local" not in detail.text


@pytest.mark.asyncio
async def test_builds_cross_workspace_returns_404_across_all_endpoints(owner_cookies):
    other = await _seed_build_fixture(status="running", workspace_id=OTHER_WS)
    bid = other["build_id"]
    aid = other["artifact_id"]
    async with _client(owner_cookies) as client:
        assert (await client.get(f"/api/v1/ci/builds/{bid}")).status_code == 404
        assert (await client.get(f"/api/v1/ci/builds/{bid}/log")).status_code == 404
        assert (await client.get(f"/api/v1/ci/builds/{bid}/artifacts")).status_code == 404
        assert (await client.get(f"/api/v1/ci/builds/{bid}/artifacts/{aid}")).status_code == 404
        assert (await client.post(f"/api/v1/ci/builds/{bid}/stop", json={"reason": "cross"})).status_code == 404
        assert (await client.get(f"/api/v1/ci/builds/{bid}/events")).status_code == 404


@pytest.mark.asyncio
async def test_log_paging_download_redaction_and_artifact_download_and_traversal(owner_cookies, monkeypatch):
    seeded = await _seed_build_fixture(status="success")
    bid = seeded["build_id"]
    aid = seeded["artifact_id"]

    async def fake_stream(*args, **kwargs):  # noqa: ANN002, ANN003
        yield b"<testsuite tests='305'/>"

    monkeypatch.setattr(ci_builds_route, "stream_artifact_bytes", fake_stream)

    async with _client(owner_cookies) as client:
        log_res = await client.get(f"/api/v1/ci/builds/{bid}/log?after_seq=0")
        assert log_res.status_code == 200, log_res.text
        text = log_res.json()["chunks"][0]["text"]
        assert "secret_leak_abc123" not in text
        assert "[REDACTED]" in text

        dl_log = await client.get(f"/api/v1/ci/builds/{bid}/log?download=1")
        assert dl_log.status_code == 200
        assert "attachment" in dl_log.headers["content-disposition"]
        assert dl_log.headers["x-content-type-options"] == "nosniff"
        assert "secret_leak_abc123" not in dl_log.text

        art_res = await client.get(f"/api/v1/ci/builds/{bid}/artifacts/{aid}")
        assert art_res.status_code == 200
        assert art_res.content == b"<testsuite tests='305'/>"
        assert 'filename="pytest.xml"' in art_res.headers["content-disposition"]
        assert art_res.headers["x-content-type-options"] == "nosniff"

    # Tampered traversal path in DB must be rejected with 400
    bad_art_id = make_id("art-trav")
    async with db() as session:
        session.add(
            CIBuildArtifact(
                id=bad_art_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                build_id=bid,
                file_name="passwd",
                relative_path="../../etc/passwd",
            )
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        bad = await client.get(f"/api/v1/ci/builds/{bid}/artifacts/{bad_art_id}")
        assert bad.status_code == 400


@pytest.mark.asyncio
async def test_stop_queued_and_running_builds_and_auditor_forbidden(owner_cookies, monkeypatch):
    queued = await _seed_build_fixture(status="queued")
    running = await _seed_build_fixture(status="running")
    calls: list[tuple[str, str]] = []

    async def fake_cancel(connector, queue_id, **kwargs):  # noqa: ANN001, ANN003
        calls.append(("cancel", queue_id))
        return 204

    async def fake_stop(connector, build_url, **kwargs):  # noqa: ANN001, ANN003
        calls.append(("stop", build_url))
        return 302

    monkeypatch.setattr(ci_builds_route, "cancel_queue_item", fake_cancel)
    monkeypatch.setattr(ci_builds_route, "stop_build", fake_stop)
    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins.local")

    auditor = seed_owner_session(auth_mod.auth_store, email="auditor-b2@a.local", role="auditor")
    async with _client(auditor) as aud_client:
        assert (await aud_client.post(f"/api/v1/ci/builds/{running['build_id']}/stop")).status_code == 403

    async with _client(owner_cookies) as client:
        r_q = await client.post(f"/api/v1/ci/builds/{queued['build_id']}/stop", json={"reason": "Cancel queue test"})
        assert r_q.status_code == 200, r_q.text
        assert r_q.json()["status"] == "aborted"

        r_r = await client.post(f"/api/v1/ci/builds/{running['build_id']}/stop", json={"reason": "Abort running test"})
        assert r_r.status_code == 200, r_r.text
        assert r_r.json()["status"] == "aborted"

        # Stopping terminal build returns 409
        r_again = await client.post(f"/api/v1/ci/builds/{running['build_id']}/stop")
        assert r_again.status_code == 409

    assert ("cancel", "77") in calls
    assert any(kind == "stop" for kind, _ in calls)

    async with db() as session:
        audits = (
            await session.execute(
                select(AuditLog).where(
                    AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                    AuditLog.action == "ci.build_stopped",
                )
            )
        ).scalars().all()
        assert len(audits) == 2


@pytest.mark.asyncio
async def test_sarif_ingest_links_matching_ci_build_and_leaves_unmatched_unlinked(owner_cookies):
    seeded = await _seed_build_fixture(status="success")
    minimal_sarif = {
        "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": "semgrep", "rules": []}}, "results": []}],
    }
    async with _client(owner_cookies) as client:
        linked = await client.post(
            "/api/v1/ingest/sarif",
            json={
                "service_name": "payments-api",
                "scanner_name": "semgrep",
                "external_run_id": "42",
                "branch": "main",
                "git_sha": "2664cd618a9c",
                "sarif": minimal_sarif,
            },
        )
        assert linked.status_code in {200, 201}, linked.text

        unlinked = await client.post(
            "/api/v1/ingest/sarif",
            json={
                "service_name": "payments-api",
                "scanner_name": "trivy",
                "external_run_id": "9999",
                "branch": "main",
                "git_sha": "2664cd618a9c",
                "sarif": minimal_sarif,
            },
        )
        assert unlinked.status_code in {200, 201}, unlinked.text

        detail = await client.get(f"/api/v1/ci/builds/{seeded['build_id']}")
        assert detail.status_code == 200
        runs = detail.json()["linked_scan_runs"]
        assert len(runs) == 1
        assert runs[0]["external_run_id"] == "42"

        scan_runs = await client.get("/api/v1/scan-runs")
        assert scan_runs.status_code == 200
        by_ext = {r["external_run_id"]: r for r in scan_runs.json()["items"]}
        assert by_ext["42"]["ci_build_id"] == seeded["build_id"]
        assert by_ext["9999"]["ci_build_id"] is None


@pytest.mark.asyncio
async def test_artifact_size_cap_failed_stop_and_mcp_token_rejection(owner_cookies, monkeypatch):
    seeded = await _seed_build_fixture(status="running")
    bid = seeded["build_id"]
    aid = seeded["artifact_id"]

    async def fake_too_large(*args, **kwargs):  # noqa: ANN002, ANN003
        raise ci_builds_route.ArtifactTooLargeError("Artifact exceeds maximum allowed download size")
        yield b""  # pragma: no cover

    monkeypatch.setattr(ci_builds_route, "stream_artifact_bytes", fake_too_large)
    async with _client(owner_cookies) as client:
        res_413 = await client.get(f"/api/v1/ci/builds/{bid}/artifacts/{aid}")
        assert res_413.status_code == 413

    async def fake_stop_fail(*args, **kwargs):  # noqa: ANN002, ANN003
        return 500

    monkeypatch.setattr(ci_builds_route, "stop_build", fake_stop_fail)
    async with _client(owner_cookies) as client:
        res_502 = await client.post(f"/api/v1/ci/builds/{bid}/stop", json={"reason": "test fail"})
        assert res_502.status_code == 502

    # Human dashboard still works when MCP_ENABLED=False
    monkeypatch.setattr(settings, "mcp_enabled", False)
    async with _client(owner_cookies) as client:
        ok_human = await client.get("/api/v1/ci/builds")
        assert ok_human.status_code == 200
    monkeypatch.setattr(settings, "mcp_enabled", True)

    # MCP token cannot call dashboard build endpoints (403)
    async with _client(owner_cookies) as client:
        tok_res = await client.post(
            "/api/v1/mcp-tokens",
            json={"name": "b5-mcp", "scopes": ["mcp:read", "mcp:trigger"]},
        )
        assert tok_res.status_code == 201, tok_res.text
        raw_tok = tok_res.json()["token"]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {raw_tok}"},
    ) as mcp_client:
        denied = await mcp_client.get("/api/v1/ci/builds")
        assert denied.status_code == 403
