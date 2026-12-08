"""N2 tests: Webhook delivery store, retry backoff, DLQ dead_letter, replay, and tenant isolation."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading

import httpx
import pytest
from sqlalchemy import select

from app.core import auth as auth_mod
from app.core.database import get_session_factory
from app.main import app
from app.models.domain import AuditLog, Workspace
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session


class _FlakyWebhookStub:
    def __init__(self) -> None:
        self.status_code = 502
        self.received: list[dict] = []

    def start(self) -> tuple[ThreadingHTTPServer, str]:
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:  # noqa: A002
                return

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                stub.received.append(json.loads(raw.decode("utf-8")))
                self.send_response(stub.status_code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                body = json.dumps({"ok": stub.status_code < 300}).encode("utf-8")
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, f"http://127.0.0.1:{port}/hook"


@pytest.mark.asyncio
async def test_webhook_delivery_retries_into_dlq_replays_and_audits(owner_cookies):
    stub = _FlakyWebhookStub()
    server, hook_url = stub.start()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
            # Allow loopback target explicitly via workspace SSRF allowlist
            patch_resp = await client.patch(
                "/api/v1/settings",
                json={"allow_private_connector_hosts": ["127.0.0.1"]},
            )
            assert patch_resp.status_code == 200, patch_resp.text

            enq = await client.post(
                "/api/v1/webhooks/deliveries",
                json={
                    "provider": "github_actions",
                    "event_type": "scan.completed",
                    "target_url": hook_url,
                    "payload": {"scan_run_id": "run-123", "gate_passed": False},
                    "max_attempts": 3,
                },
            )
            assert enq.status_code == 201, enq.text
            delivery_id = enq.json()["id"]
            assert enq.json()["status"] == "queued"

            # Force 3 delivery attempts against 502 stub -> must transition to dead_letter
            for expected_attempt, expected_status in [(1, "failed"), (2, "failed"), (3, "dead_letter")]:
                proc = await client.post(
                    "/api/v1/webhooks/deliveries/process",
                    json={"limit": 10, "force": True},
                )
                assert proc.status_code == 200, proc.text
                listed = await client.get("/api/v1/webhooks/deliveries")
                assert listed.status_code == 200
                item = next(row for row in listed.json()["items"] if row["id"] == delivery_id)
                assert item["attempt_count"] == expected_attempt
                assert item["status"] == expected_status
                assert item["last_status_code"] == 502

            # Filter DLQ directly
            dlq_list = await client.get("/api/v1/webhooks/deliveries", params={"status": "dead_letter"})
            assert dlq_list.status_code == 200
            assert any(row["id"] == delivery_id for row in dlq_list.json()["items"])

            # Cross-tenant isolation: tenant B cannot list or replay tenant A's delivery
            factory = get_session_factory()
            async with factory() as db:
                ws_b = Workspace(name="Webhook Tenant B", slug="webhook-tenant-b-n2")
                db.add(ws_b)
                await db.commit()
                await db.refresh(ws_b)
                ws_b_id = ws_b.id
            tenant_b_cookies = seed_owner_session(
                auth_mod.auth_store,
                email="wh-b-owner@devsecops.io",
                workspace_id=ws_b_id,
            )
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test", cookies=tenant_b_cookies
            ) as client_b:
                other_list = await client_b.get("/api/v1/webhooks/deliveries")
                assert other_list.status_code == 200
                assert other_list.json()["items"] == []
                other_replay = await client_b.post(f"/api/v1/webhooks/deliveries/{delivery_id}/replay")
                assert other_replay.status_code == 404

            # Flip stub to 200 OK and replay from DLQ -> succeeds
            stub.status_code = 200
            replay = await client.post(f"/api/v1/webhooks/deliveries/{delivery_id}/replay")
            assert replay.status_code == 200, replay.text
            replayed = replay.json()
            assert replayed["status"] == "delivered"
            assert replayed["last_status_code"] == 200
            assert replayed["delivered_at"] is not None

            # Verify immutable audit trail
            async with factory() as db:
                actions = list(
                    (
                        await db.execute(
                            select(AuditLog.action).where(
                                AuditLog.workspace_id == DEFAULT_TEST_WS_ID,
                                AuditLog.resource_id == delivery_id,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
            assert "webhook_delivery.enqueued" in actions
            assert "webhook_delivery.dead_lettered" in actions
            assert "webhook_delivery.replayed" in actions
            assert "webhook_delivery.delivered" in actions
    finally:
        server.shutdown()
        server.server_close()
