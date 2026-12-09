"""Phase B1 tests: Jenkins client parsers, monitor lifecycle, redaction, log cap, leasing, and restart resume."""

import json
from pathlib import Path
import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.ssrf import SSRFBlockedError
from app.models.domain import CIBuild, CIBuildArtifact, CIBuildLogChunk
from app.services import jenkins_builds, jenkins_monitor
from app.services.jenkins_builds import (
    ArtifactPathError,
    normalize_wfapi_stages,
    rebase_jenkins_build_url,
    redact_console_text,
    sanitize_artifact_relative_path,
    validate_same_origin_url,
)
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import db, make_id, seed_connector, seed_workspace

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "jenkins"


def _resp(status: int, *, json_body: dict | None = None, text: str | None = None, headers: dict | None = None) -> httpx.Response:
    req = httpx.Request("GET", "http://jenkins.local:8080/api/json")
    if json_body is not None:
        return httpx.Response(status, json=json_body, headers=headers or {}, request=req)
    return httpx.Response(status, text=text or "", headers=headers or {}, request=req)


def test_stage_normalizer_flattens_nested_stages_and_statuses():
    wf = json.loads((FIXTURES / "wfapi_describe.json").read_text(encoding="utf-8"))
    stages = normalize_wfapi_stages(wf)
    assert len(stages) == 7
    names = [s["name"] for s in stages]
    assert "Checkout" in names
    assert "SAST: Semgrep" in names
    nested_semgrep = next(s for s in stages if s["name"] == "SAST: Semgrep")
    assert nested_semgrep["parent_name"] == "Security Scanners"
    skipped = next(s for s in stages if "smoke test" in s["name"])
    assert skipped["status"] == "skipped"
    failed = next(s for s in stages if s["name"] == "Secret scan")
    assert failed["status"] == "failure"
    assert "exit code 1" in (failed["error_message"] or "")


def test_console_redaction_strips_secrets_and_extra_credentials():
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.supersecret\n"
        "password=MySuperPassword123 token=ghp_abcdef1234567890\n"
        "export KEY=dsh_mcp_live_secret_token_99\n"
        "Using custom_demo_secret_pw for build\n"
    )
    redacted = redact_console_text(raw, extra_secrets=["custom_demo_secret_pw"])
    assert "supersecret" not in redacted
    assert "MySuperPassword123" not in redacted
    assert "ghp_abcdef1234567890" not in redacted
    assert "dsh_mcp_live_secret_token_99" not in redacted
    assert "custom_demo_secret_pw" not in redacted
    assert "[REDACTED]" in redacted


def test_same_origin_and_artifact_path_guards():
    assert (
        validate_same_origin_url("http://jenkins.local:8080", "http://jenkins.local:8080/job/ci/5/")
        == "http://jenkins.local:8080/job/ci/5/"
    )
    with pytest.raises(SSRFBlockedError):
        validate_same_origin_url("http://jenkins.local:8080", "http://169.254.169.254/job/ci/5/")

    assert (
        rebase_jenkins_build_url("http://jenkins:8080", "http://localhost:8080/job/devsecops-hub-ci/1/", 1)
        == "http://jenkins:8080/job/devsecops-hub-ci/1/"
    )
    assert (
        rebase_jenkins_build_url("http://jenkins:8080", "https://ci.example.com/job/sec/job/api/42/", 42)
        == "http://jenkins:8080/job/sec/job/api/42/"
    )
    for bad_exec in (
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:8080/job/ci/99/",
        "http://localhost:8080/job/../script/1/",
        "http://localhost:8080/job/ci/1/?evil=1",
    ):
        with pytest.raises(SSRFBlockedError):
            rebase_jenkins_build_url("http://jenkins:8080", bad_exec, 1)

    assert sanitize_artifact_relative_path("backend/build-reports/pytest.xml") == "backend/build-reports/pytest.xml"
    for bad in ("../secret", "/etc/passwd", "a\\b\\c", "a/../b", "bad\x00name"):
        with pytest.raises(ArtifactPathError):
            sanitize_artifact_relative_path(bad)


@pytest.mark.asyncio
async def test_monitor_queue_blocked_then_started_running_and_success_with_dedup(monkeypatch):
    conn_id = make_id("jk-mon-1")
    build_id = make_id("build-mon-1")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="Demo Jenkins",
            base_url="http://jenkins.local:8080",
            api_token="admin:secret-pass-999",
        )
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                queue_id="901",
                queue_url="http://jenkins.local:8080/queue/item/901/",
                status="queued",
            )
        )
        await session.commit()

    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins.local")
    q_blocked = json.loads((FIXTURES / "queue_blocked.json").read_text(encoding="utf-8"))
    q_exec = json.loads((FIXTURES / "queue_executable.json").read_text(encoding="utf-8"))
    b_run = json.loads((FIXTURES / "build_running.json").read_text(encoding="utf-8"))
    b_ok = json.loads((FIXTURES / "build_success.json").read_text(encoding="utf-8"))
    wf = json.loads((FIXTURES / "wfapi_describe.json").read_text(encoding="utf-8"))
    log1 = (FIXTURES / "progressive_text_chunk1.txt").read_text(encoding="utf-8") + "\nAuthorization: Bearer topsecret12345\n"
    log2 = (FIXTURES / "progressive_text_chunk2.txt").read_text(encoding="utf-8")

    phase = {"step": 1}

    async def fake_safe_request(method, url, **kwargs):  # noqa: ANN001, ANN003
        if "/queue/item/901/api/json" in url:
            return _resp(200, json_body=q_blocked if phase["step"] == 1 else q_exec)
        if "/wfapi/describe" in url:
            return _resp(200, json_body=wf)
        if "/logText/progressiveText" in url:
            if "start=0" in url:
                return _resp(200, text=log1, headers={"X-Text-Size": str(len(log1.encode())), "X-More-Data": "true"})
            if phase["step"] == 3:
                return _resp(200, text="", headers={"X-Text-Size": str(len(log1.encode())), "X-More-Data": "true"})
            return _resp(200, text=log2, headers={"X-Text-Size": str(len(log1.encode()) + len(log2.encode())), "X-More-Data": "false"})
        if "/api/json" in url:
            return _resp(200, json_body=b_run if phase["step"] < 4 else b_ok)
        return _resp(404)

    monkeypatch.setattr(jenkins_builds, "safe_request", fake_safe_request)

    # Step 1: queued & blocked with reason
    async with db() as session:
        assert await jenkins_monitor.poll_single_build(session, build_id, worker_id="w1") is True
        row = await session.get(CIBuild, build_id)
        assert row is not None and row.status == "queued"
        assert "already in progress" in (row.queue_reason or "")
        assert row.build_number is None

    # Step 2: executable assigned -> running, stages, chunk1 redacted
    phase["step"] = 2
    async with db() as session:
        assert await jenkins_monitor.poll_single_build(session, build_id, worker_id="w1") is True
        row = await session.get(CIBuild, build_id)
        assert row is not None and row.status == "running"
        assert row.build_number == b_ok["number"]
        assert row.wfapi_available is True
        assert len(row.stage_json) == 7
        chunks = (await session.execute(select(CIBuildLogChunk).where(CIBuildLogChunk.build_id == build_id))).scalars().all()
        assert len(chunks) == 1
        assert "topsecret12345" not in chunks[0].content

    # Step 3: duplicate poll with no new log bytes -> does NOT duplicate chunk
    phase["step"] = 3
    async with db() as session:
        await jenkins_monitor.poll_single_build(session, build_id, worker_id="w1")
        chunks = (await session.execute(select(CIBuildLogChunk).where(CIBuildLogChunk.build_id == build_id))).scalars().all()
        assert len(chunks) == 1

    # Step 4: completion -> success, chunk2 appended, 13 artifacts persisted
    phase["step"] = 4
    async with db() as session:
        await jenkins_monitor.poll_single_build(session, build_id, worker_id="w1")
        row = await session.get(CIBuild, build_id)
        assert row is not None and row.status == "success" and row.result == "success"
        assert row.duration_ms == b_ok["duration"]
        assert row.completed_at is not None
        chunks = (await session.execute(select(CIBuildLogChunk).where(CIBuildLogChunk.build_id == build_id).order_by(CIBuildLogChunk.seq))).scalars().all()
        assert len(chunks) == 2
        arts = (await session.execute(select(CIBuildArtifact).where(CIBuildArtifact.build_id == build_id))).scalars().all()
        assert len(arts) == 13


@pytest.mark.asyncio
async def test_log_cap_truncation_and_multi_worker_lease(monkeypatch):
    conn_id = make_id("jk-cap")
    build_id = make_id("build-cap")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="Cap Jenkins",
            base_url="http://jenkins.local:8080",
            api_token="admin:token",
        )
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                build_number=5,
                build_url="http://jenkins.local:8080/job/devsecops-hub-ci/5/",
                status="running",
            )
        )
        await session.commit()

    # Worker 1 claims lease; Worker 2 is blocked from double-polling
    async with db() as s1, db() as s2:
        assert await jenkins_monitor.claim_build_lease(s1, build_id, "worker-a", lease_seconds=60) is True
        assert await jenkins_monitor.claim_build_lease(s2, build_id, "worker-b", lease_seconds=60) is False

    # Now test log cap truncation on worker-a
    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins.local")
    monkeypatch.setattr(settings, "ci_build_max_log_bytes", 1024)
    huge = "A" * 4096

    async def fake_huge(method, url, **kwargs):  # noqa: ANN001, ANN003
        if "/wfapi/describe" in url:
            return _resp(404)
        if "/logText/progressiveText" in url:
            return _resp(200, text=huge, headers={"X-Text-Size": str(len(huge)), "X-More-Data": "true"})
        return _resp(200, json_body={"number": 5, "building": True, "result": None, "duration": 0, "estimatedDuration": 10000, "artifacts": []})

    monkeypatch.setattr(jenkins_builds, "safe_request", fake_huge)
    async with db() as session:
        await jenkins_monitor.poll_single_build(session, build_id, worker_id="worker-a")
        row = await session.get(CIBuild, build_id)
        assert row is not None and row.log_truncated is True
        assert row.wfapi_available is False
        chunk = (await session.execute(select(CIBuildLogChunk).where(CIBuildLogChunk.build_id == build_id))).scalar_one()
        assert "truncated" in chunk.content.lower()


@pytest.mark.asyncio
async def test_monitor_restart_resumes_active_build_from_db(monkeypatch):
    conn_id = make_id("jk-resume")
    build_id = make_id("build-resume")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="Resume Jenkins",
            base_url="http://jenkins.local:8080",
            api_token="admin:token",
        )
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                build_number=77,
                build_url="http://jenkins.local:8080/job/devsecops-hub-ci/77/",
                status="running",
                lease_owner="crashed-worker",
                lease_until=None,
            )
        )
        await session.commit()

    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins.local")

    async def fake_done(method, url, **kwargs):  # noqa: ANN001, ANN003
        if "/wfapi/describe" in url:
            return _resp(404)
        if "/logText/progressiveText" in url:
            return _resp(200, text="resumed log\n", headers={"X-Text-Size": "12", "X-More-Data": "false"})
        return _resp(200, json_body={"number": 77, "building": False, "result": "SUCCESS", "duration": 9000, "estimatedDuration": 10000, "artifacts": []})

    monkeypatch.setattr(jenkins_builds, "safe_request", fake_done)
    polled = await jenkins_monitor.poll_active_builds_once(db, worker_id="restarted-worker")
    assert polled == 1
    async with db() as session:
        row = await session.get(CIBuild, build_id)
        assert row is not None and row.status == "success" and row.result == "success"


@pytest.mark.asyncio
async def test_stop_build_and_cancel_queue_send_csrf_crumb_and_handle_missing_build(monkeypatch):
    conn_id = make_id("jk-crumb-stop")
    build_id = make_id("build-missing")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        conn = await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=conn_id,
            provider="jenkins",
            name="Crumb Jenkins",
            base_url="http://jenkins.local:8080",
            api_token="admin:crumb-token",
        )
        session.add(
            CIBuild(
                id=build_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                connector_id=conn_id,
                job_name="devsecops-hub-ci",
                build_number=88,
                build_url="http://jenkins.local:8080/job/devsecops-hub-ci/88/",
                status="running",
            )
        )
        await session.commit()

    monkeypatch.setattr(settings, "allow_private_connector_hosts", "jenkins.local")
    seen_posts: list[dict] = []

    async def fake_crumb(*args, **kwargs):  # noqa: ANN002, ANN003
        return ("Jenkins-Crumb", "crumb-xyz-123")

    async def fake_post(method, url, **kwargs):  # noqa: ANN001, ANN003
        seen_posts.append({"method": method, "url": url, "headers": kwargs.get("headers") or {}})
        return _resp(302)

    monkeypatch.setattr(jenkins_builds, "_fetch_jenkins_crumb", fake_crumb)
    monkeypatch.setattr(jenkins_builds, "safe_request", fake_post)

    st_stop = await jenkins_builds.stop_build(
        conn, "http://jenkins.local:8080/job/devsecops-hub-ci/88/", allowlist=["jenkins.local"]
    )
    st_cancel = await jenkins_builds.cancel_queue_item(conn, "555", allowlist=["jenkins.local"])
    assert st_stop == 302
    assert st_cancel == 302
    assert seen_posts[0]["url"].endswith("/88/stop")
    assert seen_posts[0]["headers"]["Jenkins-Crumb"] == "crumb-xyz-123"
    assert seen_posts[1]["url"].endswith("/queue/cancelItem?id=555")
    assert seen_posts[1]["headers"]["Jenkins-Crumb"] == "crumb-xyz-123"

    # Disappeared build (HTTP 404) transitions cleanly to status='unknown'
    async def fake_404(method, url, **kwargs):  # noqa: ANN001, ANN003
        return _resp(404)

    monkeypatch.setattr(jenkins_builds, "safe_request", fake_404)
    async with db() as session:
        await jenkins_monitor.poll_single_build(session, build_id, worker_id="w-miss")
        row = await session.get(CIBuild, build_id)
        assert row is not None and row.status == "unknown"
        assert row.completed_at is not None
        assert "no longer exists" in (row.last_error_sanitized or "").lower()
