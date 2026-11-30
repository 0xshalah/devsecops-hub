"""The flexibility contract: every list can be paged, sorted and filtered, and what the UI shows
must match what the export writes.
"""

import httpx
import pytest

from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import db, make_id, seed_finding, seed_scan_run, seed_workspace

SVC = make_id("svc-flex")


async def _seed_findings(count: int = 25) -> None:
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        for i in range(count):
            await seed_finding(
                session,
                DEFAULT_TEST_WS_ID,
                finding_id=make_id(f"finding-flex-{i}"),
                service_id=SVC,
                service_name="flex-api",
                rule_id=f"RULE-{i:02d}",
                title=f"Finding {i:02d}",
                # spread the numbers so sorting is observable
                epss_score=round(i / count, 2),
                cvss_score=float(5 + (i % 5)),
                risk_score=float(100 - i),
                priority_band="P0_CRITICAL" if i % 2 == 0 else "P3_LOW",
            )
        await session.commit()


async def _seed_runs() -> None:
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_scan_run(
            session, DEFAULT_TEST_WS_ID, run_id=make_id("run-flex-fail"),
            service_id=SVC, service_name="flex-api", gate_decision="FAIL", commit_sha="aaa111",
        )
        await seed_scan_run(
            session, DEFAULT_TEST_WS_ID, run_id=make_id("run-flex-pass"),
            service_id=SVC, service_name="flex-api", gate_decision="PASS", commit_sha="bbb222",
        )
        await session.commit()


def _client(cookies):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", cookies=cookies)


@pytest.mark.asyncio
async def test_findings_are_paged_and_report_the_real_total(owner_cookies):
    await _seed_findings(25)
    async with _client(owner_cookies) as client:
        res = await client.get("/api/v1/findings", params={"page": 2, "page_size": 10})
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 25
        assert body["page"] == 2
        assert body["page_size"] == 10
        assert len(body["items"]) == 10

        last = await client.get("/api/v1/findings", params={"page": 3, "page_size": 10})
        assert len(last.json()["items"]) == 5


@pytest.mark.asyncio
async def test_findings_sort_is_applied_server_side(owner_cookies):
    await _seed_findings(10)
    async with _client(owner_cookies) as client:
        by_epss = (await client.get("/api/v1/findings", params={"sort": "epss", "page_size": 100})).json()
        scores = [row["epss_score"] for row in by_epss["items"]]
        assert scores == sorted(scores, reverse=True)

        oldest = (await client.get("/api/v1/findings", params={"sort": "oldest", "page_size": 100})).json()
        assert len(oldest["items"]) == 10


@pytest.mark.asyncio
async def test_findings_csv_export_matches_the_filter(owner_cookies):
    await _seed_findings(12)
    async with _client(owner_cookies) as client:
        res = await client.get("/api/v1/findings/export", params={"severity": "critical"})
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/csv")
        assert "attachment" in res.headers["content-disposition"]
        lines = [line for line in res.text.strip().splitlines() if line]
        assert lines[0].startswith("id,service_name,scanner_name")

        # the file must contain exactly what the table would show for the same filter
        listed = (await client.get("/api/v1/findings", params={"severity": "critical", "page_size": 100})).json()
        assert len(lines) == 1 + listed["total"]


@pytest.mark.asyncio
async def test_scan_runs_can_be_filtered_and_counted(owner_cookies):
    await _seed_runs()
    async with _client(owner_cookies) as client:
        failed = (await client.get("/api/v1/scan-runs", params={"gate_decision": "FAIL"})).json()
        assert failed["total"] == 1
        assert failed["items"][0]["gate_decision"] == "FAIL"

        by_service = (
            await client.get("/api/v1/scan-runs", params={"service_id": SVC, "page_size": 1})
        ).json()
        assert by_service["total"] == 2
        assert len(by_service["items"]) == 1

        page2 = (
            await client.get("/api/v1/scan-runs", params={"service_id": SVC, "page": 2, "page_size": 1})
        ).json()
        assert page2["page"] == 2
        assert len(page2["items"]) == 1
        assert page2["items"][0]["id"] != by_service["items"][0]["id"]

        search = (await client.get("/api/v1/scan-runs", params={"q": "aaa111"})).json()
        assert search["total"] == 1


@pytest.mark.asyncio
async def test_audit_logs_filter_by_action_prefix_and_actor(owner_cookies):
    async with _client(owner_cookies) as client:
        await client.patch("/api/v1/settings", json={"max_risk_acceptance_days": 45})

        res = (await client.get("/api/v1/audit-logs", params={"action": "settings."})).json()
        assert res["total"] >= 1
        assert all(item["action"].startswith("settings.") for item in res["items"])

        nobody = (await client.get("/api/v1/audit-logs", params={"actor_email": "no-such-actor"})).json()
        assert nobody["total"] == 0
        assert nobody["items"] == []


@pytest.mark.asyncio
async def test_settings_expose_gate_switches(owner_cookies):
    async with _client(owner_cookies) as client:
        patched = await client.patch(
            "/api/v1/settings", json={"block_on_kev": False, "block_on_critical_count": 3}
        )
        assert patched.status_code == 200
        body = patched.json()
        assert body["block_on_kev"] is False
        assert body["block_on_critical_count"] == 3

        again = (await client.get("/api/v1/settings")).json()
        assert again["block_on_kev"] is False
        assert again["block_on_critical_count"] == 3


@pytest.mark.asyncio
async def test_saved_views_round_trip(owner_cookies):
    async with _client(owner_cookies) as client:
        created = await client.post(
            "/api/v1/views",
            json={"name": "KEV overdue", "scope": "findings", "query": {"kev_only": "true", "status": "open"}},
        )
        assert created.status_code == 201, created.text
        view = created.json()
        assert view["is_mine"] is True

        listed = (await client.get("/api/v1/views", params={"scope": "findings"})).json()
        assert [item["name"] for item in listed["items"]] == ["KEV overdue"]
        assert listed["items"][0]["query"]["kev_only"] == "true"

        duplicate = await client.post(
            "/api/v1/views", json={"name": "KEV overdue", "scope": "findings", "query": {}}
        )
        assert duplicate.status_code == 409

        removed = await client.delete(f"/api/v1/views/{view['id']}")
        assert removed.status_code == 204
        after = (await client.get("/api/v1/views", params={"scope": "findings"})).json()
        assert after["items"] == []


@pytest.mark.asyncio
async def test_saved_views_are_private_to_their_owner(owner_cookies):
    async with _client(owner_cookies) as client:
        created = await client.post(
            "/api/v1/views", json={"name": "Mine only", "scope": "findings", "query": {}}
        )
        view_id = created.json()["id"]

    other = seed_owner_session(
        __import__("app.core.auth", fromlist=["auth_store"]).auth_store,
        email="other-view@devsecops.example.com",
        workspace_id=DEFAULT_TEST_WS_ID,
        role="developer",
    )
    async with _client(other) as client:
        listed = (await client.get("/api/v1/views", params={"scope": "findings"})).json()
        assert listed["items"] == []
        assert (await client.delete(f"/api/v1/views/{view_id}")).status_code == 404
