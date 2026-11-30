"""The flexibility contract: every list can be paged, sorted and filtered, and what the UI shows
must match what the export writes.
"""

import httpx
import pytest
from uuid import NAMESPACE_DNS, uuid5

from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID, seed_owner_session
from tests.db_seed import (
    db,
    make_id,
    seed_connector,
    seed_finding,
    seed_membership,
    seed_scan_run,
    seed_workspace,
)

SVC = make_id("svc-flex")
WS_OTHER = str(uuid5(NAMESPACE_DNS, "devsecops-hub.test.ws_summary_other"))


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


@pytest.mark.asyncio
async def test_audit_saved_views_are_available_to_auditors(owner_cookies):
    """An auditor can read the audit trail, so they must be able to save a view of it."""
    from app.core.auth import auth_store  # local import keeps the module table clean

    auditor = seed_owner_session(
        auth_store,
        email="auditor-views@devsecops.example.com",
        workspace_id=DEFAULT_TEST_WS_ID,
        role="auditor",
    )
    async with _client(auditor) as client:
        created = await client.post(
            "/api/v1/views",
            json={"name": "Connector builds", "scope": "audit_logs", "query": {"action": "connector."}},
        )
        assert created.status_code == 201, created.text
        view_id = created.json()["id"]

        listed = (await client.get("/api/v1/views", params={"scope": "audit_logs"})).json()
        assert [item["name"] for item in listed["items"]] == ["Connector builds"]

        forbidden = await client.post(
            "/api/v1/views",
            json={"name": "Findings I cannot triage", "scope": "findings", "query": {}},
        )
        assert forbidden.status_code == 403

        assert (await client.delete(f"/api/v1/views/{view_id}")).status_code == 204


@pytest.mark.asyncio
async def test_attestation_filters_narrow_the_list(owner_cookies):
    """The supply-chain filters must narrow on the server, and the summary must follow."""
    digest_a = "sha256:" + "b" * 64
    digest_b = "sha256:" + "c" * 64
    async with _client(owner_cookies) as client:
        created_a = await client.post(
            "/api/v1/ingest/attestation",
            json={
                "service_id": "payments-api",
                "image_ref": "ghcr.io/org/payments:1.2.0",
                "image_digest": digest_a,
                "verification_status": "verified",
            },
        )
        assert created_a.status_code == 201, created_a.text
        created_b = await client.post(
            "/api/v1/ingest/attestation",
            json={
                "service_id": "search-api",
                "image_ref": "ghcr.io/org/search:2.0.0",
                "image_digest": digest_b,
                "verification_status": "failed",
            },
        )
        assert created_b.status_code == 201, created_b.text

        by_service = (
            await client.get("/api/v1/attestations", params={"service_id": created_a.json()["service_id"]})
        ).json()
        assert [item["service_name"] for item in by_service["items"]] == ["payments-api"]
        assert by_service["summary"]["total"] == 1

        by_status = (
            await client.get("/api/v1/attestations", params={"verification_status": "failed"})
        ).json()
        assert [item["service_name"] for item in by_status["items"]] == ["search-api"]
        assert by_status["summary"]["failed"] == 1

        by_digest = (await client.get("/api/v1/attestations", params={"image_digest": digest_b})).json()
        assert [item["service_name"] for item in by_digest["items"]] == ["search-api"]


@pytest.mark.asyncio
async def test_notification_type_filter_and_read_all(owner_cookies):
    """The notification list filters by event type on the server, and read-all clears the badge."""
    from datetime import datetime, timezone

    from app.models.notification import InAppNotification

    now = datetime.now(timezone.utc)
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        session.add_all(
            [
                InAppNotification(
                    id=make_id("notif-gate"),
                    workspace_id=DEFAULT_TEST_WS_ID,
                    recipient_user_id=None,
                    event_type="policy_gate_failed",
                    severity="critical",
                    title="Gate failed",
                    body="",
                    metadata_json={},
                    created_at=now,
                ),
                InAppNotification(
                    id=make_id("notif-kev"),
                    workspace_id=DEFAULT_TEST_WS_ID,
                    recipient_user_id=None,
                    event_type="kev_detected",
                    severity="high",
                    title="KEV detected",
                    body="",
                    metadata_json={},
                    created_at=now,
                ),
                InAppNotification(
                    id=make_id("notif-scan"),
                    workspace_id=DEFAULT_TEST_WS_ID,
                    recipient_user_id=None,
                    event_type="scan_completed",
                    severity="info",
                    title="Scan completed",
                    body="",
                    metadata_json={},
                    read_at=now,
                    created_at=now,
                ),
            ]
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        filtered = (await client.get("/api/v1/notifications", params={"event_type": "policy_gate_failed"})).json()
        assert [item["event_type"] for item in filtered["items"]] == ["policy_gate_failed"]
        assert filtered["unread_count"] == 1

        everything = (await client.get("/api/v1/notifications")).json()
        assert len(everything["items"]) == 3
        assert everything["unread_count"] == 2

        read_all = await client.post("/api/v1/notifications/read-all")
        assert read_all.status_code == 200
        assert read_all.json()["marked_count"] == 2

        unknown = await client.get("/api/v1/notifications", params={"event_type": "not_a_type"})
        assert unknown.status_code == 422

        after = (await client.get("/api/v1/notifications", params={"unread_only": True})).json()
        assert after["items"] == []
        assert after["unread_count"] == 0


@pytest.mark.asyncio
async def test_workspace_member_summary_and_roster():
    """Every workspace row carries a member summary, and its roster is readable without Settings."""
    from app.core.auth import auth_store

    owner = seed_owner_session(auth_store, email="ws-summary-owner@a.local", role="owner")
    owner_id = auth_store.users_by_email["ws-summary-owner@a.local"]
    seed_owner_session(auth_store, email="ws-summary-dev@a.local", role="developer")
    dev_id = auth_store.users_by_email["ws-summary-dev@a.local"]
    stranger = seed_owner_session(
        auth_store, email="ws-summary-stranger@b.local", workspace_id=WS_OTHER, role="owner"
    )

    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_workspace(session, WS_OTHER)
        await seed_membership(session, DEFAULT_TEST_WS_ID, owner_id, "owner")
        await seed_membership(session, DEFAULT_TEST_WS_ID, dev_id, "developer")
        await seed_membership(session, WS_OTHER, auth_store.users_by_email["ws-summary-stranger@b.local"], "owner")
        await session.commit()

    async with _client(owner) as client:
        listed = (await client.get("/api/v1/workspaces")).json()
        summary = next(item for item in listed["items"] if str(item["id"]) == DEFAULT_TEST_WS_ID)
        assert summary["member_count"] == 2
        assert summary["role_counts"] == {"owner": 1, "developer": 1}

        roster = (await client.get(f"/api/v1/workspaces/{DEFAULT_TEST_WS_ID}/members")).json()
        assert roster["member_count"] == 2
        assert {row["user_id"] for row in roster["items"]} == {owner_id, dev_id}
        assert roster["role_counts"] == {"owner": 1, "developer": 1}

        forbidden = await client.get(f"/api/v1/workspaces/{WS_OTHER}/members")
        assert forbidden.status_code == 404

    async with _client(stranger) as client:
        own = (await client.get(f"/api/v1/workspaces/{WS_OTHER}/members")).json()
        assert own["member_count"] == 1
        assert own["items"][0]["role"] == "owner"


@pytest.mark.asyncio
async def test_settings_restore_defaults_is_scoped_and_audited(owner_cookies):
    async with _client(owner_cookies) as client:
        changed = await client.patch(
            "/api/v1/settings",
            json={
                "sla_targets_days": {"kev": 1, "P0_CRITICAL": 2, "P1_HIGH": 3, "P2_MEDIUM": 4, "P3_LOW": 5},
                "composite_risk_weights": {"cvss": 0.9, "epss": 0.05, "kev": 0.03, "exposure": 0.02},
                "raw_sarif_retention_days": 365,
            },
        )
        assert changed.status_code == 200, changed.text

        restored = await client.post(
            "/api/v1/settings/defaults",
            json={"sections": ["sla", "risk_weights", "retention"]},
        )
        assert restored.status_code == 200, restored.text
        body = restored.json()
        assert body["sla_targets_days"] == {
            "kev": 7,
            "P0_CRITICAL": 7,
            "P1_HIGH": 14,
            "P2_MEDIUM": 30,
            "P3_LOW": 90,
        }
        assert body["composite_risk_weights"] == {
            "cvss": 0.35,
            "epss": 0.30,
            "kev": 0.25,
            "exposure": 0.15,
        }
        assert body["raw_sarif_retention_days"] == 90

        audit = (
            await client.get("/api/v1/audit-logs", params={"action": "settings.defaults_restored"})
        ).json()
        assert audit["total"] == 1
        assert audit["items"][0]["metadata_json"]["sections"] == ["retention", "risk_weights", "sla"]

        # A scoped reset must not touch the sections the caller left out.
        tweaked = await client.patch("/api/v1/settings", json={"sla_targets_days": {"kev": 2}})
        assert tweaked.status_code == 200, tweaked.text
        only_retention = await client.post("/api/v1/settings/defaults", json={"sections": ["retention"]})
        assert only_retention.status_code == 200
        after = (await client.get("/api/v1/settings")).json()
        assert after["sla_targets_days"]["kev"] == 2
        assert after["raw_sarif_retention_days"] == 90


@pytest.mark.asyncio
async def test_connector_health_filter_and_paging(owner_cookies):
    healthy_id = make_id("conn-healthy")
    degraded_id = make_id("conn-degraded")
    github_id = make_id("conn-github")
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        healthy = await seed_connector(
            session, DEFAULT_TEST_WS_ID, connector_id=healthy_id, provider="jenkins", name="CI Healthy"
        )
        degraded = await seed_connector(
            session, DEFAULT_TEST_WS_ID, connector_id=degraded_id, provider="jenkins", name="CI Degraded"
        )
        github = await seed_connector(
            session, DEFAULT_TEST_WS_ID, connector_id=github_id, provider="github", name="GH Actions"
        )
        healthy.last_health_status = "healthy"
        degraded.last_health_status = "degraded"
        github.last_health_status = "auth_error"
        await session.commit()

    async with _client(owner_cookies) as client:
        degraded_only = (await client.get("/api/v1/connectors", params={"health": "degraded"})).json()
        assert degraded_only["total"] == 1
        assert [row["name"] for row in degraded_only["items"]] == ["CI Degraded"]
        assert degraded_only["items"][0]["health_status"] == "degraded"

        first = (
            await client.get("/api/v1/connectors", params={"provider": "jenkins", "page": 1, "page_size": 1})
        ).json()
        assert first["total"] == 2
        assert len(first["items"]) == 1
        second = (
            await client.get("/api/v1/connectors", params={"provider": "jenkins", "page": 2, "page_size": 1})
        ).json()
        assert len(second["items"]) == 1
        assert {first["items"][0]["id"], second["items"][0]["id"]} == {healthy_id, degraded_id}

        searched = (await client.get("/api/v1/connectors", params={"q": "GH Actions"})).json()
        assert searched["total"] == 1
        assert searched["items"][0]["id"] == github_id


@pytest.mark.asyncio
async def test_policy_decision_filter(owner_cookies):
    """Policy Gates narrow by the gate decision the policy enforces: block or allow."""
    from datetime import datetime, timezone

    from app.models.domain import PolicyGate

    now = datetime.now(timezone.utc)
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        session.add_all(
            [
                PolicyGate(
                    id=make_id("policy-block"),
                    workspace_id=DEFAULT_TEST_WS_ID,
                    name="Blocking Gate",
                    decision="pass",
                    fail_closed=True,
                    rules_json={},
                    enabled=True,
                    evaluated_at=now,
                ),
                PolicyGate(
                    id=make_id("policy-warn"),
                    workspace_id=DEFAULT_TEST_WS_ID,
                    name="Warn Gate",
                    decision="pass",
                    fail_closed=False,
                    rules_json={},
                    enabled=False,
                    evaluated_at=now,
                ),
            ]
        )
        await session.commit()

    async with _client(owner_cookies) as client:
        blocked = (await client.get("/api/v1/policies", params={"decision": "block"})).json()
        assert [row["name"] for row in blocked["items"]] == ["Blocking Gate"]

        allowed = (await client.get("/api/v1/policies", params={"decision": "allow"})).json()
        assert [row["name"] for row in allowed["items"]] == ["Warn Gate"]

        searched = (await client.get("/api/v1/policies", params={"q": "Warn"})).json()
        assert [row["name"] for row in searched["items"]] == ["Warn Gate"]

        active = (await client.get("/api/v1/policies", params={"enabled": "true"})).json()
        assert [row["name"] for row in active["items"]] == ["Blocking Gate"]


@pytest.mark.asyncio
async def test_bulk_triage_updates_every_selected_finding(owner_cookies):
    await _seed_findings(3)
    async with _client(owner_cookies) as client:
        listed = (await client.get("/api/v1/findings", params={"page_size": 10})).json()
        ids = [row["id"] for row in listed["items"]]

        res = await client.post(
            "/api/v1/findings/bulk-triage",
            json={"ids": ids, "status": "resolved", "triage_reason": "fixed in batch"},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["updated_count"] == 3
        assert body["failed"] == []

        after = (await client.get("/api/v1/findings", params={"page_size": 10})).json()
        assert {row["status"] for row in after["items"]} == {"resolved"}


@pytest.mark.asyncio
async def test_bulk_triage_reports_missing_ids_without_failing_the_batch(owner_cookies):
    await _seed_findings(1)
    async with _client(owner_cookies) as client:
        real = (await client.get("/api/v1/findings", params={"page_size": 1})).json()["items"][0]["id"]
        res = await client.post(
            "/api/v1/findings/bulk-triage",
            json={"ids": [real, "00000000-0000-4000-8000-000000000000"], "status": "in_progress"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["updated_count"] == 1
        assert len(body["failed"]) == 1


@pytest.mark.asyncio
async def test_bulk_revoke_tokens(owner_cookies):
    async with _client(owner_cookies) as client:
        ids = []
        for name in ("token-a", "token-b"):
            created = await client.post(
                "/api/v1/mcp-tokens", json={"name": name, "scopes": ["mcp:read"], "expires_in_days": 7}
            )
            assert created.status_code == 201, created.text
            ids.append(created.json()["id"])

        res = await client.post("/api/v1/mcp-tokens/bulk-revoke", json={"ids": ids})
        assert res.status_code == 200, res.text
        assert res.json()["revoked_count"] == 2

        listed = (await client.get("/api/v1/mcp-tokens")).json()["items"]
        assert {row["status"] for row in listed if row["id"] in ids} == {"revoked"}


@pytest.mark.asyncio
async def test_bulk_enable_policies(owner_cookies):
    async with _client(owner_cookies) as client:
        created = await client.post(
            "/api/v1/policies", json={"name": "Batch policy", "rules_json": {"severity_threshold": "high"}}
        )
        assert created.status_code == 201, created.text
        policy_id = created.json()["id"]

        res = await client.post(
            "/api/v1/policies/bulk-enable", json={"ids": [policy_id], "enabled": False}
        )
        assert res.status_code == 200, res.text
        assert res.json()["updated_count"] == 1

        listed = (await client.get("/api/v1/policies")).json()["items"]
        target = next(row for row in listed if row["id"] == policy_id)
        assert target["enabled"] is False


@pytest.mark.asyncio
async def test_scan_runs_csv_export(owner_cookies):
    await _seed_runs()
    async with _client(owner_cookies) as client:
        res = await client.get("/api/v1/scan-runs/export", params={"gate_decision": "FAIL"})
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/csv")
        lines = [line for line in res.text.strip().splitlines() if line]
        assert lines[0].startswith("id,service_name,scanner_name")
        assert len(lines) == 2
