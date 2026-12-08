"""R3 tests: Staging deploy, promote guard, one-command rollback, deployment audit, and CLI rollback timing."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session

ROOT_DIR = Path(__file__).resolve().parents[2]


@pytest.mark.asyncio
async def test_staging_deploy_promote_guard_one_command_rollback_and_audit(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # Deploy v1 to staging
        dep_v1 = await client.post(
            "/api/v1/platform/deployments",
            json={
                "environment": "staging",
                "action": "deploy",
                "git_sha": "1111111111111111111111111111111111111111",
                "image_digest": "sha256:aaa111",
                "smoke_passed": True,
                "duration_seconds": 12.4,
                "notes": "initial staging release",
            },
        )
        assert dep_v1.status_code == 201, dep_v1.text
        v1_id = dep_v1.json()["id"]

        # Promoting an un-staged SHA to production MUST fail 409
        bad_promote = await client.post(
            "/api/v1/platform/deployments",
            json={
                "environment": "production",
                "action": "promote",
                "git_sha": "9999999999999999999999999999999999999999",
                "smoke_passed": True,
                "duration_seconds": 5.0,
            },
        )
        assert bad_promote.status_code == 409

        # Promoting staged v1 to production succeeds
        promote_v1 = await client.post(
            "/api/v1/platform/deployments",
            json={
                "environment": "production",
                "action": "promote",
                "git_sha": "1111111111111111111111111111111111111111",
                "image_digest": "sha256:aaa111",
                "smoke_passed": True,
                "duration_seconds": 8.1,
            },
        )
        assert promote_v1.status_code == 201, promote_v1.text

        # Deploy v2 to staging, then trigger one-command rollback back to v1
        dep_v2 = await client.post(
            "/api/v1/platform/deployments",
            json={
                "environment": "staging",
                "action": "deploy",
                "git_sha": "2222222222222222222222222222222222222222",
                "image_digest": "sha256:bbb222",
                "smoke_passed": True,
                "duration_seconds": 11.0,
            },
        )
        assert dep_v2.status_code == 201, dep_v2.text

        rb = await client.post(
            "/api/v1/platform/deployments/rollback",
            json={"environment": "staging", "smoke_passed": True, "duration_seconds": 4.2, "notes": "drill"},
        )
        assert rb.status_code == 200, rb.text
        rb_body = rb.json()
        assert rb_body["action"] == "rollback"
        assert rb_body["git_sha"] == "1111111111111111111111111111111111111111"
        assert rb_body["previous_deployment_id"] == v1_id

        listed = await client.get("/api/v1/platform/deployments")
        assert listed.status_code == 200
        assert listed.json()["active_by_environment"]["staging"]["git_sha"] == "1111111111111111111111111111111111111111"

        # Cross-tenant isolation
        factory = get_session_factory()
        async with factory() as db:
            ws_b = Workspace(name="Deploy Tenant B", slug="deploy-tenant-b-r3")
            db.add(ws_b)
            await db.commit()
            await db.refresh(ws_b)
            ws_b_id = ws_b.id
        cookies_b = seed_owner_session(auth_mod.auth_store, email="dep-b@devsecops.io", workspace_id=ws_b_id)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=cookies_b) as client_b:
            other = await client_b.get("/api/v1/platform/deployments")
            assert other.status_code == 200
            assert other.json()["items"] == []

        async with factory() as db:
            actions = set(
                (
                    await db.execute(
                        select(AuditLog.action).where(AuditLog.workspace_id == DEFAULT_TEST_WS_ID)
                    )
                )
                .scalars()
                .all()
            )
        assert {"release.deploy", "release.promote", "release.rollback"}.issubset(actions)


def test_deploy_and_one_command_rollback_cli_scripts(tmp_path: Path):
    deploy_script = ROOT_DIR / "scripts" / "deploy_release.py"
    rollback_script = ROOT_DIR / "scripts" / "rollback_release.py"
    assert deploy_script.is_file()
    assert rollback_script.is_file()

    class StubHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/health", "/api/v1/health/ready"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            elif self.path == "/api/v1/status":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"service":"devsecops-hub","status":"ok"}')
            elif self.path == "/metrics":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"db_up 1\n")
            else:
                self.send_response(404)
                self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    target = f"http://127.0.0.1:{port}"
    state_file = tmp_path / "deploy-state.json"
    try:
        d1 = subprocess.run(
            [
                sys.executable,
                str(deploy_script),
                "--env",
                "staging",
                "--sha",
                "aaaa1111",
                "--target-url",
                target,
                "--state-file",
                str(state_file),
            ],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        assert d1.returncode == 0, d1.stderr + d1.stdout
        assert "deploy_ok" in d1.stdout

        d2 = subprocess.run(
            [
                sys.executable,
                str(deploy_script),
                "--env",
                "staging",
                "--sha",
                "bbbb2222",
                "--target-url",
                target,
                "--state-file",
                str(state_file),
            ],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        assert d2.returncode == 0, d2.stderr + d2.stdout

        rb = subprocess.run(
            [
                sys.executable,
                str(rollback_script),
                "--env",
                "staging",
                "--target-url",
                target,
                "--state-file",
                str(state_file),
            ],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        assert rb.returncode == 0, rb.stderr + rb.stdout
        assert "rollback_ok" in rb.stdout
        state = json.loads(state_file.read_text(encoding="utf-8"))
        assert state["active"]["staging"]["git_sha"] == "aaaa1111"
    finally:
        server.shutdown()
        server.server_close()
