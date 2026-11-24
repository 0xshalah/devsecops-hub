from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.main import app
from app.routes import findings as findings_route
from app.routes import settings_connectors as sc
from app.services.findings_service import FindingsStore, seed_realistic_findings
from app.services.settings_service import WorkspaceState


@pytest.fixture(autouse=True)
def _reset_findings_store():
    sc.state = WorkspaceState()
    findings_route.store = FindingsStore()
    seed_realistic_findings(findings_route.store, sc.state.sla_targets_days)
    yield


@pytest.mark.asyncio
async def test_findings_filter_and_rbvm_descending_sort(owner_cookies):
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


def test_first_seen_at_never_resets_on_reingest():
    existing = findings_route.store.findings["fnd_001"]
    original_first_seen = existing.first_seen_at
    later = datetime.now(timezone.utc) + timedelta(hours=4)

    reingested = findings_route.store.upsert_finding(existing, seen_at=later)
    assert reingested.first_seen_at == original_first_seen
    assert reingested.last_seen_at == later


@pytest.mark.asyncio
async def test_triage_lifecycle_resolved_at_policy_limits_and_audit_log(owner_cookies):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        # Missing reason for false_positive -> 422
        r_no_reason = await client.patch("/api/v1/findings/fnd_002/triage", json={"status": "false_positive"})
        assert r_no_reason.status_code == 422

        # risk_accepted_until beyond max_risk_acceptance_days (90d) -> 422
        too_far = (datetime.now(timezone.utc) + timedelta(days=120)).isoformat()
        r_too_far = await client.patch(
            "/api/v1/findings/fnd_002/triage",
            json={"status": "risk_accepted", "triage_reason": "Waiting Q2 refactor", "risk_accepted_until": too_far},
        )
        assert r_too_far.status_code == 422

        # Resolve -> sets resolved_at and logs audit entry
        r_res = await client.patch(
            "/api/v1/findings/fnd_002/triage",
            json={"status": "resolved", "triage_reason": "Patched via core/ssrf.py"},
        )
        assert r_res.status_code == 200
        assert r_res.json()["resolved_at"] is not None
        assert len(r_res.json()["audit_trail"]) == 1

        # Reopen -> clears resolved_at and appends second audit entry
        r_open = await client.patch(
            "/api/v1/findings/fnd_002/triage",
            json={"status": "open", "triage_reason": "Regression in staging"},
        )
        assert r_open.status_code == 200
        assert r_open.json()["resolved_at"] is None
        assert len(r_open.json()["audit_trail"]) == 2

        detail = await client.get("/api/v1/findings/fnd_002")
        assert detail.status_code == 200
        assert "rbvm_breakdown" in detail.json()
        assert len(detail.json()["audit_trail"]) == 2
