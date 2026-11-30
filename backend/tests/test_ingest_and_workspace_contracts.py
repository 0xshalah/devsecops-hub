"""Contract tests for two things that bit us while running the stack for real:

1. `/api/v1/ingest/sarif` used to name the service field `service_id` even though CI pipelines send a
   repository *name* there. `service_name` is now the honest field and `service_id` stays as a
   deprecated alias, so both spellings must resolve to the same single service row (no duplicates).
2. Without Postgres the bearer path resolves workspaces from the in-memory auth store. Creating a
   workspace used to write SQL only, so the caller could not read the workspace it had just created.
"""

import httpx
import pytest

from app.main import app


def _sarif(rule_id: str = "CKV_AWS_111", message: str = "Public bucket") -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "Checkov", "rules": [{"id": rule_id}]}},
                "results": [
                    {
                        "ruleId": rule_id,
                        "level": "error",
                        "message": {"text": message},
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
async def test_ingest_accepts_service_name_and_legacy_service_id(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        modern = await client.post(
            "/api/v1/ingest/sarif",
            json={"service_name": "payments-api", "sarif": _sarif()},
        )
        assert modern.status_code == 200, modern.text
        modern_service_id = modern.json()["service_id"]

        legacy = await client.post(
            "/api/v1/ingest/sarif",
            json={"service_id": "payments-api", "sarif": _sarif("CKV_AWS_222")},
        )
        assert legacy.status_code == 200, legacy.text
        # The deprecated alias must hit the same service row, not create a second one.
        assert legacy.json()["service_id"] == modern_service_id

        services = await client.get("/api/v1/services")
        assert services.status_code == 200
        names = [item["name"] for item in services.json()["items"]]
        assert names.count("payments-api") == 1


@pytest.mark.asyncio
async def test_ingest_rejects_a_payload_without_any_service_field(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.post("/api/v1/ingest/sarif", json={"sarif": _sarif()})
        assert res.status_code == 422


@pytest.mark.asyncio
async def test_workspace_created_without_postgres_is_immediately_readable(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        created = await client.post(
            "/api/v1/workspaces",
            json={"name": "Tenant Baru", "mode": "team", "switch_active": True},
        )
        assert created.status_code == 201, created.text
        workspace_id = created.json()["id"]

        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200, me.text
        body = me.json()
        # The freshly created workspace must be visible to the caller straight away.
        assert workspace_id in [ws["id"] for ws in body["workspaces"]]
        role_by_ws = {ws["id"]: ws["role"] for ws in body["workspaces"]}
        assert role_by_ws[workspace_id] == "owner"

        switched = await client.post(
            "/api/v1/auth/switch-workspace", json={"workspace_id": workspace_id}
        )
        assert switched.status_code == 200, switched.text
        assert switched.json()["active_workspace"]["id"] == workspace_id

        # And the new workspace is actually addressable through the bearer path.
        settings = await client.get("/api/v1/settings", headers={"x-workspace-id": workspace_id})
        assert settings.status_code == 200, settings.text
