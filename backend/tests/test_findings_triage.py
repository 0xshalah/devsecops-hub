import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.main import app
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import FND_002, db, seed_realistic_findings, seed_workspace


async def _seed_findings(workspace_id: str = DEFAULT_TEST_WS_ID) -> None:
    async with db() as session:
        await seed_workspace(session, workspace_id)
        await seed_realistic_findings(session, workspace_id)
        await session.commit()


def _sample_sarif(
    rule_id: str = "CVE-2026-48710", file_path: str = "backend/requirements.txt", line: int = 14
) -> dict:
    return {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "trivy",
                        "rules": [
                            {
                                "id": rule_id,
                                "shortDescription": {"text": "Critical dependency vulnerability"},
                                "properties": {
                                    "security-severity": "9.1",
                                    "tags": ["CWE-644", "OWASP-A01:2021"],
                                },
                            }
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": rule_id,
                        "message": {"text": "Upgrade starlette package"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": file_path},
                                    "region": {"startLine": line},
                                }
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.mark.asyncio
async def test_findings_filter_and_rbvm_descending_sort(owner_cookies):
    await _seed_findings()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.get("/api/v1/findings")
        assert res.status_code == 200
        items = res.json()["items"]
        scores = [i["composite_risk_score"] for i in items]
        assert scores == sorted(scores, reverse=True)

        kev = await client.get("/api/v1/findings", params={"kev_only": "true"})
        assert kev.status_code == 200
        assert len(kev.json()["items"]) >= 2
        assert all(i["is_kev"] for i in kev.json()["items"])

        overdue = await client.get("/api/v1/findings", params={"sla_overdue": "true"})
        assert overdue.status_code == 200
        assert all(i["sla_overdue"] for i in overdue.json()["items"])

        search = await client.get("/api/v1/findings", params={"q": "CVE-2026-48710", "scanner_name": "trivy"})
        assert search.status_code == 200
        assert len(search.json()["items"]) == 1
        assert search.json()["items"][0]["cve_id"] == "CVE-2026-48710"


@pytest.mark.asyncio
async def test_first_seen_at_never_resets_on_reingest(owner_cookies):
    """Re-ingesting the same fingerprint updates last_seen_at but preserves first_seen_at."""
    payload = {
        "service_id": "svc_ingest",
        "exposure": "internet_facing_prod",
        "external_run_id": "gh-run-9001",
        "git_sha": "abcdef123456",
        "branch": "main",
        "scanner_name": "trivy",
        "sarif": _sample_sarif(),
        "epss_overrides": {"CVE-2026-48710": 0.89},
        "kev_cves": ["CVE-2026-48710"],
    }

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        first = await client.post("/api/v1/ingest/sarif", json=payload)
        assert first.status_code == 200
        assert first.json()["finding_count"] == 1

        listed = await client.get("/api/v1/findings")
        assert listed.status_code == 200 and listed.json()["total"] == 1
        item = listed.json()["items"][0]
        original_first_seen = item["first_seen_at"]
        original_last_seen = item["last_seen_at"]

        # A later scan run of the same fingerprint must not reset first_seen_at
        await asyncio.sleep(0.02)
        reingest = await client.post(
            "/api/v1/ingest/sarif",
            json={**payload, "external_run_id": "gh-run-9002", "git_sha": "999999aaaaaa"},
        )
        assert reingest.status_code == 200
        assert reingest.json()["idempotent_replay"] is False

        detail = await client.get(f"/api/v1/findings/{item['id']}")
        assert detail.status_code == 200
        body = detail.json()
        assert body["first_seen_at"] == original_first_seen
        assert datetime.fromisoformat(body["last_seen_at"]) > datetime.fromisoformat(original_last_seen)


@pytest.mark.asyncio
async def test_triage_lifecycle_resolved_at_policy_limits_and_audit_log(owner_cookies):
    await _seed_findings()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # Missing reason for false_positive -> 422
        r_no_reason = await client.patch(
            f"/api/v1/findings/{FND_002}/triage", json={"status": "false_positive"}
        )
        assert r_no_reason.status_code == 422

        # risk_accepted_until beyond max_risk_acceptance_days (90d) -> 422
        too_far = (datetime.now(timezone.utc) + timedelta(days=120)).isoformat()
        r_too_far = await client.patch(
            f"/api/v1/findings/{FND_002}/triage",
            json={
                "status": "risk_accepted",
                "triage_reason": "Waiting Q2 refactor",
                "risk_accepted_until": too_far,
            },
        )
        assert r_too_far.status_code == 422

        # Resolve -> sets resolved_at and logs audit entry
        r_res = await client.patch(
            f"/api/v1/findings/{FND_002}/triage",
            json={"status": "resolved", "triage_reason": "Patched via core/ssrf.py"},
        )
        assert r_res.status_code == 200
        assert r_res.json()["resolved_at"] is not None
        assert len(r_res.json()["audit_trail"]) == 1

        # Reopen -> clears resolved_at and appends second audit entry
        r_open = await client.patch(
            f"/api/v1/findings/{FND_002}/triage",
            json={"status": "open", "triage_reason": "Regression in staging"},
        )
        assert r_open.status_code == 200
        assert r_open.json()["resolved_at"] is None
        assert len(r_open.json()["audit_trail"]) == 2

        detail = await client.get(f"/api/v1/findings/{FND_002}")
        assert detail.status_code == 200
        assert "rbvm_breakdown" in detail.json()
        assert len(detail.json()["audit_trail"]) == 2


@pytest.mark.asyncio
async def test_finding_assignee_is_saved_filtered_and_audited(owner_cookies):
    await _seed_findings()
    assignee = "22222222-2222-4222-8222-222222222222"
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.patch(
            f"/api/v1/findings/{FND_002}/triage",
            json={
                "status": "in_progress",
                "triage_reason": "Assigned to platform",
                "assigned_to": assignee,
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["assigned_to"] == assignee
        assert res.json()["audit_trail"][0]["new_status"] == "in_progress"

        filtered = await client.get("/api/v1/findings", params={"assigned_to": assignee})
        assert filtered.status_code == 200
        assert [item["id"] for item in filtered.json()["items"]] == [FND_002]
