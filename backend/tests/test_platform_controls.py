"""Platform controls: legal hold, entitlements, quota, and MCP kill switch."""

import httpx
import pytest

from app.core.config import settings
from app.main import app


def _sarif(rule_id: str = "CKV_AWS_111") -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "Checkov", "rules": [{"id": rule_id}]}},
                "results": [
                    {
                        "ruleId": rule_id,
                        "level": "error",
                        "message": {"text": "Public bucket"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": "infra/main.tf"},
                                    "region": {"startLine": 12},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.mark.asyncio
async def test_legal_hold_blocks_purge_until_released(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        ingest = await client.post(
            "/api/v1/ingest/sarif", json={"service_name": "legal-hold-api", "sarif": _sarif()}
        )
        assert ingest.status_code == 200, ingest.text
        finding_id = (await client.get("/api/v1/findings")).json()["items"][0]["id"]

        created = await client.post(
            "/api/v1/platform/legal-holds",
            json={"resource_type": "finding", "resource_id": finding_id, "reason": "litigation hold"},
        )
        assert created.status_code == 201, created.text
        hold_id = created.json()["id"]

        archived = await client.post(
            "/api/v1/records/bulk-archive",
            json={"type": "finding", "ids": [finding_id], "reason": "cleanup"},
        )
        assert archived.status_code == 200, archived.text

        blocked = await client.post(
            "/api/v1/records/bulk-purge",
            json={"type": "finding", "ids": [finding_id], "force": True},
        )
        assert blocked.status_code == 409
        assert "Legal hold" in blocked.text

        released = await client.post(
            f"/api/v1/platform/legal-holds/{hold_id}/release",
            json={"reason": "matter closed"},
        )
        assert released.status_code == 200, released.text
        purged = await client.post(
            "/api/v1/records/bulk-purge",
            json={"type": "finding", "ids": [finding_id], "force": True},
        )
        assert purged.status_code == 200, purged.text
        assert purged.json()["count"] == 1


@pytest.mark.asyncio
async def test_entitlement_limits_and_service_quota(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        ent = await client.get("/api/v1/platform/entitlements")
        assert ent.status_code == 200
        assert ent.json()["plan"] == "team"
        assert ent.json()["limits"]["max_services"] == 25

        patched = await client.patch("/api/v1/platform/entitlements", json={"max_services": 1})
        assert patched.status_code == 200, patched.text
        assert patched.json()["limits"]["max_services"] == 1

        first = await client.post("/api/v1/services", json={"name": "quota-api"})
        assert first.status_code == 201, first.text
        second = await client.post("/api/v1/services", json={"name": "quota-api-2"})
        assert second.status_code == 409
        assert "quota" in second.text.lower()

        usage = await client.get("/api/v1/platform/usage")
        assert usage.status_code == 200
        assert usage.json()["usage"]["services"] == 1


@pytest.mark.asyncio
async def test_mcp_kill_switch_revokes_token_access(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        created = await client.post(
            "/api/v1/mcp-tokens",
            json={"name": "agent", "scopes": ["mcp:read"], "expires_in_days": 30},
        )
        assert created.status_code == 201, created.text
        raw_token = created.json()["token"]

        settings.mcp_enabled = False
        try:
            blocked = await client.get(
                "/api/v1/mcp-tokens", headers={"Authorization": f"Bearer {raw_token}"}
            )
            assert blocked.status_code == 403
            assert "disabled" in blocked.text
        finally:
            settings.mcp_enabled = True
