"""Soft delete, Trash, restore, purge, and the guard rails around them."""

import httpx
import pytest

from datetime import timedelta

from app.core.auth import auth_store
from app.main import app
from app.models.domain import CIConnection, Finding, Service, Workspace
from app.services.settings_service import utcnow
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import (
    db,
    make_id,
    seed_connector,
    seed_finding,
    seed_membership,
    seed_scan_run,
    seed_service,
    seed_workspace,
)

WS_OTHER = make_id("ws-soft-delete-other")


def _client(cookies: dict[str, str]) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", cookies=cookies
    )


async def _seed_service(name: str = "payments-api", service_id: str | None = None) -> str:
    service_id = service_id or make_id("svc-soft")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_service(session, DEFAULT_TEST_WS_ID, service_id=service_id, name=name)
        await session.commit()
    return service_id


@pytest.mark.asyncio
async def test_service_archive_hides_restores_and_reuses_name(owner_cookies):
    service_id = await _seed_service("payments-api")
    async with _client(owner_cookies) as client:
        assert len((await client.get("/api/v1/services")).json()["items"]) == 1

        archived = await client.delete(f"/api/v1/services/{service_id}?reason=decommissioned")
        assert archived.status_code == 200, archived.text
        assert archived.json()["status"] == "archived"
        assert (await client.get("/api/v1/services")).json()["items"] == []

        again = await client.delete(f"/api/v1/services/{service_id}")
        assert again.status_code == 200, again.text
        assert again.json()["count"] == 0
        assert again.json()["skipped"] == [service_id]

        # The archived name may be reused; the partial unique index only covers active rows.
        created = await client.post(
            "/api/v1/services",
            json={"name": "payments-api", "exposure_tier": "internal_prod"},
        )
        assert created.status_code == 201, created.text
        created_id = created.json()["id"]
        assert (await client.delete(f"/api/v1/services/{created_id}")).status_code == 200

        trash = (await client.get("/api/v1/trash")).json()
        assert trash["counts"]["service"] == 2
        assert any(item["reason"] == "decommissioned" for item in trash["items"])

        restored = await client.post(
            "/api/v1/records/bulk-restore",
            json={"type": "service", "ids": [service_id]},
        )
        assert restored.status_code == 200, restored.text
        names = [item["name"] for item in (await client.get("/api/v1/services")).json()["items"]]
        assert names == ["payments-api"]


@pytest.mark.asyncio
async def test_service_impact_reports_children_and_blocks_clean_purge_claim(owner_cookies):
    service_id = await _seed_service("tollgate-api")
    async with db() as session:
        await seed_finding(
            session,
            DEFAULT_TEST_WS_ID,
            finding_id=make_id("finding-impact"),
            service_id=service_id,
            title="SQL injection",
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        res = await client.get(f"/api/v1/services/{service_id}/deletion-impact")
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["counts"]["findings"] == 1
        assert body["safe_to_purge"] is False


@pytest.mark.asyncio
async def test_finding_archive_and_bulk_archive(owner_cookies):
    service_id = await _seed_service("tollgate-api")
    finding_ids = [make_id(f"finding-bulk-{i}") for i in range(3)]
    async with db() as session:
        for index, finding_id in enumerate(finding_ids):
            await seed_finding(
                session,
                DEFAULT_TEST_WS_ID,
                finding_id=finding_id,
                service_id=service_id,
                title=f"Issue {index}",
            )
        await session.commit()

    async with _client(owner_cookies) as client:
        assert len((await client.get("/api/v1/findings")).json()["items"]) == 3
        archived = await client.post(
            "/api/v1/records/bulk-archive",
            json={"type": "finding", "ids": finding_ids, "reason": "stale scan"},
        )
        assert archived.status_code == 200, archived.text
        assert archived.json()["count"] == 3
        assert (await client.get("/api/v1/findings")).json()["items"] == []

        trash = (await client.get("/api/v1/trash")).json()
        assert trash["counts"]["finding"] == 3

        restored = await client.post(
            "/api/v1/records/bulk-restore",
            json={"type": "finding", "ids": finding_ids[:1]},
        )
        assert restored.status_code == 200
        assert len((await client.get("/api/v1/findings")).json()["items"]) == 1


@pytest.mark.asyncio
async def test_connector_archive_removes_it_from_targets(owner_cookies):
    connector_id = make_id("jk-soft")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_connector(
            session,
            DEFAULT_TEST_WS_ID,
            connector_id=connector_id,
            name="Jenkins Laptop",
            base_url="http://127.0.0.1:8080",
            api_token="admin:token",
            is_default=True,
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        assert len((await client.get("/api/v1/connectors")).json()["items"]) == 1
        assert len((await client.get("/api/v1/ci/targets")).json()["items"]) == 1
        assert (await client.delete(f"/api/v1/connectors/{connector_id}")).status_code == 200
        assert (await client.get("/api/v1/connectors")).json()["items"] == []
        assert (await client.get("/api/v1/ci/targets")).json()["items"] == []

        restored = await client.post(
            "/api/v1/records/bulk-restore",
            json={"type": "connector", "ids": [connector_id]},
        )
        assert restored.status_code == 200
        assert len((await client.get("/api/v1/connectors")).json()["items"]) == 1


@pytest.mark.asyncio
async def test_saved_view_archive_and_restore(owner_cookies):
    async with _client(owner_cookies) as client:
        created = await client.post(
            "/api/v1/views", json={"name": "Old filter", "scope": "findings", "query": {}}
        )
        view_id = created.json()["id"]
        assert (await client.delete(f"/api/v1/views/{view_id}")).status_code == 204
        assert (await client.get("/api/v1/views", params={"scope": "findings"})).json()["items"] == []

        restored = await client.post(
            "/api/v1/records/bulk-restore", json={"type": "view", "ids": [view_id]}
        )
        assert restored.status_code == 200
        names = [
            item["name"]
            for item in (await client.get("/api/v1/views", params={"scope": "findings"})).json()["items"]
        ]
        assert names == ["Old filter"]


@pytest.mark.asyncio
async def test_purge_refuses_young_rows_without_force(owner_cookies):
    service_id = await _seed_service("legacy-name")
    async with _client(owner_cookies) as client:
        assert (await client.delete(f"/api/v1/services/{service_id}")).status_code == 200

        young = await client.post(
            "/api/v1/records/bulk-purge",
            json={"type": "service", "ids": [service_id], "force": False},
        )
        assert young.status_code == 200, young.text
        assert young.json()["purged"] == []
        assert young.json()["too_young"] == [service_id]

        forced = await client.post(
            "/api/v1/records/bulk-purge",
            json={"type": "service", "ids": [service_id], "force": True},
        )
        assert forced.status_code == 200
        assert forced.json()["purged"] == [service_id]

    async with db() as session:
        assert await session.get(Service, service_id) is None


@pytest.mark.asyncio
async def test_archive_is_scoped_to_the_workspace(owner_cookies):
    other_service = make_id("svc-other-ws")
    async with db() as session:
        await seed_workspace(session, WS_OTHER, slug="ws-soft-other")
        await seed_service(
            session, WS_OTHER, service_id=other_service, name="other-service"
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        res = await client.delete(f"/api/v1/services/{other_service}")
        assert res.status_code == 404, res.text
        assert (await client.get("/api/v1/trash")).json()["counts"]["service"] == 0


@pytest.mark.asyncio
async def test_developer_cannot_archive(owner_cookies):
    service_id = await _seed_service("dev-service")
    developer = seed_owner_session(
        auth_store, email="deleter-dev@a.local", workspace_id=DEFAULT_TEST_WS_ID, role="developer"
    )
    async with _client(developer) as client:
        res = await client.delete(f"/api/v1/services/{service_id}")
        assert res.status_code == 403
        assert (await client.get("/api/v1/trash")).status_code == 403

    async with _client(owner_cookies) as client:
        assert (await client.get("/api/v1/services")).json()["items"][0]["id"] == service_id


@pytest.mark.asyncio
async def test_workspace_archive_requires_name_and_restores(owner_cookies):
    async with db() as session:
        await seed_workspace(
            session, DEFAULT_TEST_WS_ID, name="Primary SecOps", slug="primary-secops"
        )
        await seed_membership(
            session,
            DEFAULT_TEST_WS_ID,
            auth_store.users_by_email["owner@devsecops.local"],
            "owner",
        )
        ws = await session.get(Workspace, DEFAULT_TEST_WS_ID)
        if ws is not None:
            ws.name = "Primary SecOps"
            ws.slug = "primary-secops"
        await session.commit()

    async with _client(owner_cookies) as client:
        wrong = await client.delete(
            f"/api/v1/workspaces/{DEFAULT_TEST_WS_ID}?confirm_name=wrong"
        )
        assert wrong.status_code == 409, wrong.text
        archived = await client.delete(
            f"/api/v1/workspaces/{DEFAULT_TEST_WS_ID}?confirm_name=Primary%20SecOps"
        )
        assert archived.status_code == 200, archived.text
        listed = (await client.get("/api/v1/workspaces")).json()["items"]
        assert DEFAULT_TEST_WS_ID not in [item["id"] for item in listed]
        assert (await client.get("/api/v1/trash")).json()["counts"]["workspace"] == 1

        restored = await client.post(f"/api/v1/workspaces/{DEFAULT_TEST_WS_ID}/restore")
        assert restored.status_code == 200, restored.text
        listed = (await client.get("/api/v1/workspaces")).json()["items"]
        assert DEFAULT_TEST_WS_ID in [item["id"] for item in listed]


@pytest.mark.asyncio
async def test_last_owner_cannot_leave_workspace(owner_cookies):
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_membership(
            session,
            DEFAULT_TEST_WS_ID,
            auth_store.users_by_email["owner@devsecops.local"],
            "owner",
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        res = await client.post(f"/api/v1/workspaces/{DEFAULT_TEST_WS_ID}/leave")
        assert res.status_code == 409, res.text


@pytest.mark.asyncio
async def test_policy_archive_and_restore(owner_cookies):
    async with _client(owner_cookies) as client:
        created = await client.post(
            "/api/v1/policies", json={"name": "Archivable gate", "fail_closed": True}
        )
        assert created.status_code == 201, created.text
        policy_id = created.json()["id"]

        archived = await client.delete(f"/api/v1/policies/{policy_id}")
        assert archived.status_code == 200, archived.text
        assert archived.json()["status"] == "archived"
        assert (await client.get("/api/v1/policies")).json()["items"] == []
        assert (await client.get("/api/v1/trash")).json()["counts"]["policy"] == 1

        restored = await client.post(
            "/api/v1/records/bulk-restore", json={"type": "policy", "ids": [policy_id]}
        )
        assert restored.status_code == 200
        names = [item["name"] for item in (await client.get("/api/v1/policies")).json()["items"]]
        assert names == ["Archivable gate"]


@pytest.mark.asyncio
async def test_purge_expired_removes_rows_past_grace(owner_cookies):
    service_id = await _seed_service("expired-service")
    finding_id = make_id("finding-expired")
    async with db() as session:
        await seed_finding(
            session,
            DEFAULT_TEST_WS_ID,
            finding_id=finding_id,
            service_id=service_id,
            title="Old issue",
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        assert (
            await client.post(
                "/api/v1/records/bulk-archive",
                json={"type": "finding", "ids": [finding_id]},
            )
        ).status_code == 200

    async with db() as session:
        row = await session.get(Finding, finding_id)
        assert row is not None
        row.deleted_at = utcnow() - timedelta(days=31)
        await session.commit()

    async with _client(owner_cookies) as client:
        purged = await client.post("/api/v1/trash/purge-expired")
        assert purged.status_code == 200, purged.text
        assert purged.json()["purged"]["finding"] == 1
        assert (await client.get("/api/v1/trash")).json()["counts"]["finding"] == 0


@pytest.mark.asyncio
async def test_account_deletion_request_has_seven_day_grace(owner_cookies):
    async with _client(owner_cookies) as client:
        assert (await client.get("/api/v1/account/deletion")).json()["status"] == "none"

        requested = await client.post(
            "/api/v1/account/deletion", json={"reason": "leaving the team"}
        )
        assert requested.status_code == 200, requested.text
        first = requested.json()
        assert first["status"] == "pending"
        assert first["grace_days"] == 7
        assert first["execute_after"] > first["requested_at"]

        repeated = await client.post("/api/v1/account/deletion", json={})
        assert repeated.json()["requested_at"] == first["requested_at"]

        cancelled = await client.delete("/api/v1/account/deletion")
        assert cancelled.status_code == 200
        assert (await client.get("/api/v1/account/deletion")).json()["status"] == "none"


@pytest.mark.asyncio
async def test_scan_run_archive_is_hidden_from_list(owner_cookies):
    service_id = await _seed_service("scan-service")
    run_id = make_id("run-soft")
    async with db() as session:
        await seed_scan_run(
            session,
            DEFAULT_TEST_WS_ID,
            run_id=run_id,
            service_id=service_id,
            gate_decision="FAIL",
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        assert len((await client.get("/api/v1/scan-runs")).json()["items"]) == 1
        assert (await client.delete(f"/api/v1/scan-runs/{run_id}")).status_code == 200
        assert (await client.get("/api/v1/scan-runs")).json()["items"] == []
        assert (await client.get(f"/api/v1/scan-runs/{run_id}")).status_code == 404
