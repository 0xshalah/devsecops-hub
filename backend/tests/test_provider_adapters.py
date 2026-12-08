"""N1 contract tests: provider adapter registry + GitHub Actions and GitLab CI trigger/sync/webhook parity via local stub HTTP servers."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import hmac
import json
import threading
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from app.connectors.gitlab_ci import GitLabCIConfig, GitLabCIConnector
from app.connectors.registry import CONTRACT_VERSION, ProviderDomainError, build_provider_adapter
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import CIConnection, ScanRun
from app.services.settings_service import get_credential_cipher
from tests.conftest import DEFAULT_TEST_WS_ID


def _local_resolver(host: str) -> list[str]:
    return ["127.0.0.1"]


class _StubState:
    def __init__(self) -> None:
        self.gh_dispatches: list[dict] = []
        self.gl_pipelines: list[dict] = []
        self.force_status: int | None = None


def _start_stub_server(state: _StubState) -> tuple[ThreadingHTTPServer, str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def _send(self, code: int, body: dict | list | None = None) -> None:
            raw = b"" if body is None else json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            if raw:
                self.wfile.write(raw)

        def do_GET(self) -> None:
            if state.force_status is not None:
                self._send(state.force_status, {"message": "forced error"})
                return
            if self.path == "/repos/acme/payments":
                self._send(200, {"full_name": "acme/payments"})
            elif self.path == "/repos/acme/payments/actions/workflows":
                self._send(200, {"workflows": [{"id": 101, "name": "Security Gate", "path": ".github/workflows/sec.yml", "state": "active"}]})
            elif self.path.startswith("/repos/acme/payments/actions/runs"):
                self._send(200, {"workflow_runs": [{"id": 5001, "name": "semgrep", "head_branch": "main", "head_sha": "abc123", "status": "completed", "conclusion": "success"}]})
            elif self.path == "/api/v4/projects/42":
                self._send(200, {"id": 42, "path_with_namespace": "acme/payments"})
            elif self.path.startswith("/api/v4/projects/42/pipelines"):
                self._send(200, [{"id": 9001, "ref": "main", "sha": "def456", "status": "success", "web_url": "http://127.0.0.1/pipelines/9001"}])
            else:
                self._send(404, {"error": self.path})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or "0")
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            if state.force_status is not None:
                self._send(state.force_status, {"message": "forced error"})
                return
            if self.path == "/repos/acme/payments/actions/workflows/sec.yml/dispatches":
                state.gh_dispatches.append(body)
                self._send(204, None)
            elif self.path == "/api/v4/projects/42/pipeline":
                state.gl_pipelines.append(body)
                self._send(201, {"id": 9002, "ref": body.get("ref", "main"), "status": "pending", "web_url": "http://127.0.0.1/pipelines/9002"})
            else:
                self._send(404, {"error": self.path})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


@pytest.mark.asyncio
async def test_github_and_gitlab_adapters_pass_trigger_sync_and_domain_error_contract():
    state = _StubState()
    server, base_url = _start_stub_server(state)
    try:
        assert CONTRACT_VERSION == "v1"
        gh = build_provider_adapter(
            "github_actions",
            {
                "base_url": base_url,
                "owner": "acme",
                "repo": "payments",
                "token": "ghp_stub_token",
                "allow_private_hosts": ["127.0.0.1"],
                "allow_http": True,
            },
            resolver=_local_resolver,
        )
        gl = build_provider_adapter(
            "gitlab",
            {
                "base_url": base_url,
                "project_id": "42",
                "token": "glpat_stub_token",
                "allow_private_hosts": ["127.0.0.1"],
                "allow_http": True,
            },
            resolver=_local_resolver,
        )
        assert isinstance(gl, GitLabCIConnector)

        # Both providers pass health check, asset discovery, trigger, and run sync
        assert await gh.test_connection() is True
        assert await gl.test_connection() is True

        assert len(await gh.discover_assets()) == 1
        assert len(await gl.discover_assets()) == 1

        gh_trig = await gh.trigger_run(workflow_id="sec.yml", ref="main")
        assert gh_trig["dispatched"] is True
        assert len(state.gh_dispatches) == 1

        gl_trig = await gl.trigger_run(workflow_id="42", ref="main")
        assert gl_trig["dispatched"] is True
        assert gl_trig["external_run_id"] == "9002"
        assert len(state.gl_pipelines) == 1

        gh_runs = await gh.sync_runs(limit=10)
        gl_runs = await gl.sync_runs(limit=10)
        assert gh_runs[0]["external_run_id"] == "5001"
        assert gl_runs[0]["external_run_id"] == "9001"

        # Uniform domain error mapping for 401 auth_error and 429 rate_limited
        state.force_status = 401
        with pytest.raises(ProviderDomainError) as exc_401:
            await gl.sync_runs()
        assert exc_401.value.code == "auth_error"

        state.force_status = 429
        with pytest.raises(ProviderDomainError) as exc_429:
            await gl.trigger_run(workflow_id="42", ref="main")
        assert exc_429.value.code == "rate_limited"
    finally:
        server.shutdown()


@pytest.mark.asyncio
async def test_github_and_gitlab_inbound_webhooks_ingest_and_reject_replay():
    cipher = get_credential_cipher()
    gh_conn_id = str(uuid4())
    gl_conn_id = str(uuid4())
    gh_secret = "gh-webhook-secret-n1-test"
    gl_secret = "gl-webhook-secret-n1-test"

    factory = get_session_factory()
    async with factory() as db:
        db.add(
            CIConnection(
                id=gh_conn_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                provider="github_actions",
                display_name="Acme GH",
                base_url="https://api.github.com",
                credentials_ciphertext=cipher.encrypt("ghp_dummy", workspace_id=DEFAULT_TEST_WS_ID, connector_id=gh_conn_id),
                webhook_secret_ciphertext=cipher.encrypt(gh_secret, workspace_id=DEFAULT_TEST_WS_ID, connector_id=gh_conn_id),
                config_json={"owner": "acme", "repo": "payments"},
            )
        )
        db.add(
            CIConnection(
                id=gl_conn_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                provider="gitlab",
                display_name="Acme GL",
                base_url="https://gitlab.example.com",
                credentials_ciphertext=cipher.encrypt("glpat_dummy", workspace_id=DEFAULT_TEST_WS_ID, connector_id=gl_conn_id),
                webhook_secret_ciphertext=cipher.encrypt(gl_secret, workspace_id=DEFAULT_TEST_WS_ID, connector_id=gl_conn_id),
                config_json={"project_id": "42", "path_with_namespace": "acme/payments-gl"},
            )
        )
        await db.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # GitHub Actions webhook
        gh_body = json.dumps(
            {
                "action": "completed",
                "repository": {"full_name": "acme/payments"},
                "workflow_run": {"id": 7701, "name": "semgrep", "head_branch": "main", "head_sha": "aaaa1111", "conclusion": "success"},
            }
        ).encode("utf-8")
        gh_sig = "sha256=" + hmac.new(gh_secret.encode("utf-8"), gh_body, hashlib.sha256).hexdigest()
        gh_ok = await client.post(
            "/api/v1/webhooks/github",
            content=gh_body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": gh_sig,
                "X-GitHub-Delivery": "gh-deliv-n1-1",
                "X-GitHub-Event": "workflow_run",
            },
        )
        assert gh_ok.status_code == 202, gh_ok.text
        assert gh_ok.json()["scan_run_id"]

        # GitLab CI webhook: bad token -> 401, good token -> 202, duplicate delivery -> 409
        gl_payload = {
            "object_kind": "pipeline",
            "project": {"id": 42, "path_with_namespace": "acme/payments-gl"},
            "object_attributes": {"id": 8801, "ref": "main", "sha": "bbbb2222", "status": "success"},
        }
        assert (
            await client.post(
                "/api/v1/webhooks/gitlab",
                json=gl_payload,
                headers={"X-Gitlab-Token": "wrong-secret", "X-Gitlab-Event-UUID": "gl-deliv-n1-bad"},
            )
        ).status_code == 401

        gl_ok = await client.post(
            "/api/v1/webhooks/gitlab",
            json=gl_payload,
            headers={"X-Gitlab-Token": gl_secret, "X-Gitlab-Event-UUID": "gl-deliv-n1-1"},
        )
        assert gl_ok.status_code == 202, gl_ok.text
        assert gl_ok.json()["scan_run_id"]

        gl_replay = await client.post(
            "/api/v1/webhooks/gitlab",
            json=gl_payload,
            headers={"X-Gitlab-Token": gl_secret, "X-Gitlab-Event-UUID": "gl-deliv-n1-1"},
        )
        assert gl_replay.status_code == 409

    async with factory() as db:
        providers = set(
            (await db.execute(select(ScanRun.provider).where(ScanRun.workspace_id == DEFAULT_TEST_WS_ID))).scalars().all()
        )
        assert {"github_actions", "gitlab"} <= providers
