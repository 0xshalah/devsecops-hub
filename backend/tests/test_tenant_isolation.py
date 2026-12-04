"""Cross-tenant isolation: every lookup must return 404, never 403 or another tenant's row."""

from uuid import uuid4

import httpx
import pytest

from app.core import auth as auth_mod
from app.main import app
from tests.conftest import seed_owner_session


@pytest.mark.asyncio
async def test_cross_tenant_service_and_legal_hold_are_404(owner_cookies):
    other_ws = str(uuid4())
    other_cookies = seed_owner_session(
        auth_mod.auth_store,
        email=f"other-{other_ws[:8]}@devsecops.local",
        workspace_id=other_ws,
    )
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        created = await client.post("/api/v1/services", json={"name": "tenant-a-api"})
        assert created.status_code == 201, created.text
        service_id = created.json()["id"]
        hold = await client.post(
            "/api/v1/platform/legal-holds",
            json={"resource_type": "service", "resource_id": service_id, "reason": "tenant-a only"},
        )
        assert hold.status_code == 201, hold.text

    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=other_cookies) as client:
        listing = await client.get("/api/v1/services")
        assert listing.status_code == 200
        assert all(item["id"] != service_id for item in listing.json()["items"])

        patch = await client.patch(f"/api/v1/services/{service_id}", json={"name": "stolen"})
        assert patch.status_code == 404

        holds = await client.get("/api/v1/platform/legal-holds")
        assert holds.status_code == 200
        assert holds.json()["items"] == []

        release = await client.post(
            f"/api/v1/platform/legal-holds/{hold.json()['id']}/release", json={"reason": "nope"}
        )
        assert release.status_code == 404
