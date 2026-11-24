import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.connectors.github_actions import GitHubActionsConfig, GitHubActionsConnector
from app.core.config import settings
from app.core.database import get_engine
from app.main import app
from app.models.domain import AuditLog, Finding, MCPToken, NotificationChannel, Service
from app.notifiers.providers import AlertEvent, DiscordNotifier, SlackNotifier, WhatsAppNotifier
from app.routes.webhooks import _github_delivery_dedup
from app.services.notification_service import dispatch_security_event, should_dispatch_to_channel
from tests.conftest import DEFAULT_TEST_WS_ID


def _generate_rsa_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


def test_mcp_token_lifecycle_scopes_revocation_and_expiry(owner_cookies: dict[str, str]) -> None:
    client = TestClient(app)

    # Seed a service + finding in DEFAULT_TEST_WS_ID
    svc_id, finding_id = str(uuid4()), str(uuid4())

    async def _seed() -> None:
        sf = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with sf() as db:
            db.add(Service(id=svc_id, workspace_id=DEFAULT_TEST_WS_ID, name="mcp-svc"))
            db.add(
                Finding(
                    id=finding_id,
                    workspace_id=DEFAULT_TEST_WS_ID,
                    service_id=svc_id,
                    fingerprint="fp-mcp-1",
                    rule_id="R1",
                    title="MCP Test Finding",
                    severity="high",
                    triage_status="open",
                )
            )
            await db.commit()

    asyncio.run(_seed())

    # 1. Create read-only MCP token -> returns plaintext ONCE, list never exposes plaintext
    c_read = client.post(
        "/api/v1/mcp-tokens",
        cookies=owner_cookies,
        json={"name": "cursor-ro", "scopes": ["mcp:read"], "expires_in_days": 30},
    )
    assert c_read.status_code == 201
    read_token = c_read.json()["token"]
    read_id = c_read.json()["id"]
    assert read_token.startswith("dsh_mcp_")

    listing = client.get("/api/v1/mcp-tokens", cookies=owner_cookies)
    assert listing.status_code == 200
    assert read_token not in listing.text

    # 2. mcp:read can read findings, MUST get 403 on scan trigger
    assert client.get("/api/v1/findings", headers={"Authorization": f"Bearer {read_token}"}).status_code == 200
    assert (
        client.post(
            "/api/v1/scan-runs/trigger",
            headers={"Authorization": f"Bearer {read_token}"},
            json={"service_id": svc_id, "branch": "main"},
        ).status_code
        == 403
    )

    # 3. mcp:triage_propose can move to in_progress, MUST get 403 on risk_accepted/false_positive
    c_triage = client.post(
        "/api/v1/mcp-tokens",
        cookies=owner_cookies,
        json={"name": "claude-triage", "scopes": ["mcp:read", "mcp:triage_propose"], "expires_in_days": 7},
    )
    triage_token = c_triage.json()["token"]
    assert (
        client.patch(
            f"/api/v1/findings/{finding_id}/triage",
            headers={"Authorization": f"Bearer {triage_token}"},
            json={"status": "in_progress", "triage_reason": "AI agent opened PR fix"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/findings/{finding_id}/triage",
            headers={"Authorization": f"Bearer {triage_token}"},
            json={"status": "risk_accepted", "triage_reason": "Agent trying to waive"},
        ).status_code
        == 403
    )

    # 4. Revoke token -> immediate 401
    assert client.delete(f"/api/v1/mcp-tokens/{read_id}", cookies=owner_cookies).status_code == 200
    assert client.get("/api/v1/findings", headers={"Authorization": f"Bearer {read_token}"}).status_code == 401

    # 5. Expired token -> 401
    async def _expire_triage() -> None:
        sf = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with sf() as db:
            row = (await db.execute(select(MCPToken).where(MCPToken.name == "claude-triage"))).scalar_one()
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            await db.commit()

    asyncio.run(_expire_triage())
    assert client.get("/api/v1/findings", headers={"Authorization": f"Bearer {triage_token}"}).status_code == 401

    # 6. Audit logs record actor as mcp_token:claude-triage
    async def _check_actor() -> bool:
        sf = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with sf() as db:
            rows = (await db.execute(select(AuditLog).where(AuditLog.actor_email == "mcp_token:claude-triage"))).scalars().all()
            return len(rows) >= 1

    assert asyncio.run(_check_actor()) is True


@pytest.mark.asyncio
async def test_github_actions_connector_app_jwt_and_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str]] = []

    async def _handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if request.url.path.endswith("/access_tokens"):
            return httpx.Response(201, json={"token": "ghs_installation_token_123"})
        if request.url.path.endswith("/dispatches"):
            return httpx.Response(204)
        if request.url.path.endswith("/actions/runs"):
            return httpx.Response(200, json={"workflow_runs": [{"id": 9001, "name": "sec-scan", "head_branch": "main", "head_sha": "abc123", "status": "completed", "conclusion": "success"}]})
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(_handler)
    orig_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **kw: orig_client(*a, **{**kw, "transport": transport}))

    conn = GitHubActionsConnector(
        GitHubActionsConfig(
            owner="acme",
            repo="payments",
            app_id="12345",
            installation_id="67890",
            private_key_pem=_generate_rsa_pem(),
        ),
        resolver=lambda _h, _p: ["140.82.121.6"],
    )
    res = await conn.trigger_run(workflow_id="codeql.yml", ref="main")
    assert res["dispatched"] is True
    runs = await conn.sync_runs(limit=5)
    assert len(runs) == 1 and runs[0]["external_run_id"] == "9001"
    assert any("/access_tokens" in u for _, u in calls)
    assert any("/dispatches" in u for _, u in calls)


def test_github_webhook_hmac_and_replay_rejection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "api_token_hmac_secret", "gh-wh-secret-2026")
    _github_delivery_dedup._seen.clear()
    client = TestClient(app)
    body = json.dumps({"action": "completed", "repository": {"full_name": "acme/payments"}, "workflow_run": {"id": 42, "name": "semgrep", "head_sha": "deadbeef", "head_branch": "main", "conclusion": "success"}}).encode()
    sig = "sha256=" + hmac.new(b"gh-wh-secret-2026", body, hashlib.sha256).hexdigest()

    bad = client.post("/api/v1/webhooks/github", content=body, headers={"X-Hub-Signature-256": "sha256=bad", "X-GitHub-Delivery": "deliv-1", "X-GitHub-Event": "workflow_run"})
    assert bad.status_code == 401

    ok = client.post("/api/v1/webhooks/github", content=body, headers={"X-Hub-Signature-256": sig, "X-GitHub-Delivery": "deliv-1", "X-GitHub-Event": "workflow_run"})
    assert ok.status_code == 202

    replay = client.post("/api/v1/webhooks/github", content=body, headers={"X-Hub-Signature-256": sig, "X-GitHub-Delivery": "deliv-1", "X-GitHub-Event": "workflow_run"})
    assert replay.status_code == 409


@pytest.mark.asyncio
async def test_notifiers_formatting_cooldown_and_graceful_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    ev = AlertEvent(
        event_type="policy_gate_failed",
        workspace_name="Acme Sec",
        service_name="payments-api",
        title="Policy Gate Failed",
        summary="1 KEV finding blocked merge.",
        severity="critical",
        verdict="FAIL",
        kev_count=1,
        critical_count=2,
    )
    slack_payload = SlackNotifier("https://hooks.slack.com/services/T/B/X").build_payload(ev)
    assert slack_payload["blocks"][0]["type"] == "header"

    disc = DiscordNotifier("https://discord.com/api/webhooks/1/tok")
    assert disc.build_payload(ev)["embeds"][0]["color"] == DiscordNotifier.COLOR_RED
    assert disc.build_payload(AlertEvent(**{**ev.__dict__, "event_type": "sla_breach"}))["embeds"][0]["color"] == DiscordNotifier.COLOR_AMBER
    assert disc.build_payload(AlertEvent(**{**ev.__dict__, "event_type": "test_alert"}))["embeds"][0]["color"] == DiscordNotifier.COLOR_GREEN

    wa_url, wa_hdrs, wa_body = WhatsAppNotifier(mode="meta_cloud", access_token="tok", phone_number_id="123", target_phone="628123").build_request(ev)
    assert "graph.facebook.com" in wa_url and wa_body["messaging_product"] == "whatsapp" and "Bearer tok" in wa_hdrs["Authorization"]

    # Cooldown suppresses repeat alerts within cooldown_minutes
    ch = NotificationChannel(
        id=str(uuid4()),
        workspace_id=DEFAULT_TEST_WS_ID,
        provider="slack",
        name="sec-alerts",
        is_enabled=True,
        encrypted_config="",
        routing_rules={"on_policy_fail": True, "min_severity": "high", "cooldown_minutes": 15},
        last_sent_at=datetime.now(timezone.utc) - timedelta(minutes=2),
    )
    assert should_dispatch_to_channel(ch, ev) is False

    # Graceful failure: broken outbound transport MUST NOT raise
    async def _fail_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="downstream down")

    transport = httpx.MockTransport(_fail_handler)
    orig_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **kw: orig_client(*a, **{**kw, "transport": transport}))
    sf = async_sessionmaker(get_engine(), expire_on_commit=False)
    async with sf() as db:
        res = await dispatch_security_event(db, workspace_id=DEFAULT_TEST_WS_ID, event=ev, resolver=lambda _h, _p: ["93.184.216.34"])
        assert res["failed"] == 0
