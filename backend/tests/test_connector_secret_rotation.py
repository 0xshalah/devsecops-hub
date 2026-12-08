"""N3 tests: Connector webhook secret rotation with grace period, expiry/revocation, and audit."""

from datetime import timedelta
import hashlib
import hmac
import json
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, CIConnection, Workspace
from app.services.settings_service import get_credential_cipher, utcnow
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


def _sign_github(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_connector_secret_rotation_grace_period_expiry_revocation_and_audit(owner_cookies):
    secret_v1 = "gh-webhook-secret-v1-initial-0001"
    secret_v2 = "gh-webhook-secret-v2-rotated-0002"
    gl_v1 = "gl-webhook-secret-v1-initial-0001"
    gl_v2 = "gl-webhook-secret-v2-rotated-0002"

    factory = get_session_factory()
    cipher = get_credential_cipher()
    gh_id = str(uuid4())
    gl_id = str(uuid4())
    async with factory() as db:
        db.add(
            CIConnection(
                id=gh_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                provider="github_actions",
                display_name="GH Rotate Test",
                base_url="https://api.github.com",
                credentials_ciphertext=cipher.encrypt("tok", workspace_id=DEFAULT_TEST_WS_ID, connector_id=gh_id),
                webhook_secret_ciphertext=cipher.encrypt(
                    secret_v1, workspace_id=DEFAULT_TEST_WS_ID, connector_id=gh_id
                ),
                config_json={"owner": "acme", "repo": "rotate-gh"},
                is_active=True,
            )
        )
        db.add(
            CIConnection(
                id=gl_id,
                workspace_id=DEFAULT_TEST_WS_ID,
                provider="gitlab",
                display_name="GL Rotate Test",
                base_url="https://gitlab.example.com",
                credentials_ciphertext=cipher.encrypt("tok", workspace_id=DEFAULT_TEST_WS_ID, connector_id=gl_id),
                webhook_secret_ciphertext=cipher.encrypt(
                    gl_v1, workspace_id=DEFAULT_TEST_WS_ID, connector_id=gl_id
                ),
                config_json={"project_id": "42", "path_with_namespace": "acme/rotate-gl"},
                is_active=True,
            )
        )
        await db.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # Rotate GitHub webhook secret with 60m grace window
        rot = await client.post(
            f"/api/v1/connectors/{gh_id}/rotate-secret",
            json={"new_secret": secret_v2, "grace_minutes": 60},
        )
        assert rot.status_code == 200, rot.text
        rot_body = rot.json()
        assert rot_body["grace_active"] is True
        assert rot_body["webhook_secret_grace_expires_at"] is not None
        assert secret_v1 not in rot.text
        assert secret_v2 not in rot.text

        gh_payload = json.dumps(
            {
                "action": "completed",
                "repository": {"full_name": "acme/rotate-gh"},
                "workflow_run": {
                    "id": 9001,
                    "head_sha": "aaa111",
                    "head_branch": "main",
                    "name": "sec-ci",
                    "conclusion": "success",
                },
            }
        ).encode("utf-8")

        # During grace period, BOTH v1 and v2 are accepted
        r_v1 = await client.post(
            "/api/v1/webhooks/github",
            content=gh_payload,
            headers={
                "X-Hub-Signature-256": _sign_github(gh_payload, secret_v1),
                "X-GitHub-Delivery": f"del-v1-{uuid4()}",
                "X-GitHub-Event": "workflow_run",
            },
        )
        assert r_v1.status_code == 202, r_v1.text

        r_v2 = await client.post(
            "/api/v1/webhooks/github",
            content=gh_payload,
            headers={
                "X-Hub-Signature-256": _sign_github(gh_payload, secret_v2),
                "X-GitHub-Delivery": f"del-v2-{uuid4()}",
                "X-GitHub-Event": "workflow_run",
            },
        )
        assert r_v2.status_code == 202, r_v2.text

        # Explicitly revoke previous secret -> v1 must immediately fail 401, v2 still passes 202
        rev = await client.post(f"/api/v1/connectors/{gh_id}/revoke-previous-secret")
        assert rev.status_code == 200, rev.text
        assert rev.json()["grace_active"] is False

        r_v1_revoked = await client.post(
            "/api/v1/webhooks/github",
            content=gh_payload,
            headers={
                "X-Hub-Signature-256": _sign_github(gh_payload, secret_v1),
                "X-GitHub-Delivery": f"del-v1-after-{uuid4()}",
                "X-GitHub-Event": "workflow_run",
            },
        )
        assert r_v1_revoked.status_code == 401

        r_v2_after = await client.post(
            "/api/v1/webhooks/github",
            content=gh_payload,
            headers={
                "X-Hub-Signature-256": _sign_github(gh_payload, secret_v2),
                "X-GitHub-Delivery": f"del-v2-after-{uuid4()}",
                "X-GitHub-Event": "workflow_run",
            },
        )
        assert r_v2_after.status_code == 202, r_v2_after.text

        # Test natural grace window expiration on GitLab connector
        gl_rot = await client.post(
            f"/api/v1/connectors/{gl_id}/rotate-secret",
            json={"new_secret": gl_v2, "grace_minutes": 15},
        )
        assert gl_rot.status_code == 200, gl_rot.text

        gl_payload = {
            "object_kind": "pipeline",
            "project": {"id": 42, "path_with_namespace": "acme/rotate-gl"},
            "object_attributes": {"id": 77, "sha": "bbb222", "ref": "main", "status": "success"},
        }
        gl_ok_v1 = await client.post(
            "/api/v1/webhooks/gitlab",
            json=gl_payload,
            headers={"X-Gitlab-Token": gl_v1, "X-Gitlab-Event-UUID": f"gl-v1-{uuid4()}"},
        )
        assert gl_ok_v1.status_code == 202, gl_ok_v1.text

        # Fast-forward grace expiry into the past
        async with factory() as db:
            row = (await db.execute(select(CIConnection).where(CIConnection.id == gl_id))).scalar_one()
            row.webhook_secret_grace_expires_at = utcnow() - timedelta(minutes=1)
            await db.commit()

        gl_exp_v1 = await client.post(
            "/api/v1/webhooks/gitlab",
            json=gl_payload,
            headers={"X-Gitlab-Token": gl_v1, "X-Gitlab-Event-UUID": f"gl-exp-{uuid4()}"},
        )
        assert gl_exp_v1.status_code == 401

        gl_ok_v2 = await client.post(
            "/api/v1/webhooks/gitlab",
            json=gl_payload,
            headers={"X-Gitlab-Token": gl_v2, "X-Gitlab-Event-UUID": f"gl-v2-{uuid4()}"},
        )
        assert gl_ok_v2.status_code == 202, gl_ok_v2.text

        # Cross-tenant isolation: tenant B gets 404
        async with factory() as db:
            ws_b = Workspace(name="Rotate Tenant B", slug="rotate-tenant-b-n3")
            db.add(ws_b)
            await db.commit()
            await db.refresh(ws_b)
            ws_b_id = ws_b.id
        cookies_b = seed_owner_session(auth_mod.auth_store, email="rot-b@devsecops.io", workspace_id=ws_b_id)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=cookies_b) as client_b:
            cross = await client_b.post(
                f"/api/v1/connectors/{gh_id}/rotate-secret",
                json={"new_secret": "hijack-secret-value-12345"},
            )
            assert cross.status_code == 404

    # Audit log verification: both events recorded and zero plaintext secrets leaked
    async with factory() as db:
        logs = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                    AuditLog.resource_id == gh_id,
                )
            )
        ).scalars().all()
    actions = {log.action for log in logs}
    assert "connector.secret_rotated" in actions
    assert "connector.previous_secret_revoked" in actions
    serialized_meta = json.dumps([log.metadata_json for log in logs])
    assert secret_v1 not in serialized_meta
    assert secret_v2 not in serialized_meta
