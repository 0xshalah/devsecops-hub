from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.main import app
from app.routes import findings as findings_route
from app.routes import metrics as metrics_route
from app.routes import settings_connectors as sc
from app.services.findings_service import FindingRecord, FindingsStore, seed_realistic_findings
from app.services.metrics_service import ScanRunRecord, compute_overview_metrics, seed_realistic_scan_runs
from app.services.settings_service import WorkspaceState


def _make_finding(
    fid: str,
    *,
    status: str,
    priority_band: str,
    is_kev: bool,
    age_days: int,
    resolved_age_days: int | None,
    now: datetime,
) -> FindingRecord:
    first = now - timedelta(days=age_days)
    res = (now - timedelta(days=resolved_age_days)) if resolved_age_days is not None else None
    return FindingRecord(
        id=fid, workspace_id="ws_default", service_id="svc_api", service_name="tollgate-api",
        exposure="internet_facing_prod", first_run_id="r1", last_run_id="r2", fingerprint=f"fp_{fid}",
        scanner_name="trivy", category="sca", rule_id=f"RULE-{fid}", title=f"Title {fid}",
        file_path="app.py", start_line=1, snippet="", remediation_hint="", cve_id=None, cwe_id=None,
        owasp_category=None, cvss_score=8.0, epss_score=0.5, is_kev=is_kev, composite_risk_score=80.0,
        priority_band=priority_band, status=status, first_seen_at=first, last_seen_at=now,
        sla_due_at=first + timedelta(days=7), resolved_at=res,
    )


def test_mttr_excludes_fp_and_risk_accepted_and_returns_null_when_empty():
    now = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    findings = [
        _make_finding("1", status="resolved", priority_band="P0_CRITICAL", is_kev=False, age_days=10, resolved_age_days=6, now=now),  # 4d
        _make_finding("2", status="resolved", priority_band="P0_CRITICAL", is_kev=False, age_days=12, resolved_age_days=6, now=now),  # 6d
        _make_finding("3", status="false_positive", priority_band="P0_CRITICAL", is_kev=True, age_days=1, resolved_age_days=0, now=now),
        _make_finding("4", status="risk_accepted", priority_band="P0_CRITICAL", is_kev=True, age_days=2, resolved_age_days=1, now=now),
    ]
    sla = {"kev": 7, "P0_CRITICAL": 7, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}
    out = compute_overview_metrics(findings, [], sla, window="30d", now=now)

    assert out["mttr"]["critical"]["count"] == 2
    assert out["mttr"]["critical"]["mean_days"] == 5.0
    assert out["mttr"]["critical"]["median_days"] == 5.0
    assert out["mttr"]["critical"]["sla_met"] is True
    # No resolved KEV (only FP + risk_accepted) -> MUST be None, never 0
    assert out["mttr"]["kev"]["mean_days"] is None
    assert out["mttr"]["kev"]["sla_met"] is None


def test_gate_pass_rate_delta_burndown_and_age_buckets():
    now = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    findings = [
        _make_finding("a", status="open", priority_band="P0_CRITICAL", is_kev=True, age_days=3, resolved_age_days=None, now=now),      # 0_7d
        _make_finding("b", status="open", priority_band="P1_HIGH", is_kev=False, age_days=15, resolved_age_days=None, now=now),         # 8_30d
        _make_finding("c", status="in_progress", priority_band="P2_MEDIUM", is_kev=False, age_days=45, resolved_age_days=None, now=now),# 31_90d
        _make_finding("d", status="open", priority_band="P3_LOW", is_kev=False, age_days=120, resolved_age_days=None, now=now),         # 90_plus_d
        _make_finding("e", status="risk_accepted", priority_band="P1_HIGH", is_kev=False, age_days=120, resolved_age_days=None, now=now),# 90_plus_d RA
        _make_finding("f", status="resolved", priority_band="P1_HIGH", is_kev=False, age_days=10, resolved_age_days=2, now=now),
    ]
    runs = [
        ScanRunRecord("r1", "svc_api", "tollgate-api", "aaa", "main", "PASS", [], now - timedelta(days=2)),
        ScanRunRecord("r2", "svc_api", "tollgate-api", "bbb", "main", "FAIL", ["KEV active"], now - timedelta(days=5)),
        ScanRunRecord("r3", "svc_api", "tollgate-api", "ccc", "main", "FAIL", ["KEV active"], now - timedelta(days=40)),
    ]
    sla = {"kev": 7, "P0_CRITICAL": 7, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}
    out = compute_overview_metrics(findings, runs, sla, window="30d", now=now)

    assert out["policy_gate"]["pass_pct"] == 50.0
    assert out["policy_gate"]["pass_rate_delta_pct"] == 50.0  # 50% vs 0% prior
    assert out["policy_gate"]["top_block_reasons"][0]["reason"] == "KEV active"
    assert len(out["burndown"]) >= 4
    assert out["burndown"][-1]["net_open_backlog"] == 4

    by_bucket = {b["bucket"]: b for b in out["age_buckets"]}
    assert by_bucket["0_7d"]["critical"] == 1
    assert by_bucket["8_30d"]["high"] == 1
    assert by_bucket["31_90d"]["medium"] == 1
    assert by_bucket["90_plus_d"]["low"] == 1
    assert by_bucket["90_plus_d"]["risk_accepted"] == 1


@pytest.mark.asyncio
async def test_metrics_overview_endpoint_and_findings_age_bucket_filter(owner_cookies):
    sc.state = WorkspaceState()
    findings_route.store = FindingsStore()
    seed_realistic_findings(findings_route.store, sc.state.sla_targets_days)
    metrics_route.scan_runs_store = seed_realistic_scan_runs()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.get("/api/v1/metrics/overview", params={"window": "30d"})
        assert res.status_code == 200
        body = res.json()
        assert body["window"] == "30d"
        assert len(body["age_buckets"]) == 4
        assert len(body["recent_gate_runs"]) == 5

        f_res = await client.get("/api/v1/findings", params={"age_bucket": "8_30d"})
        assert f_res.status_code == 200
        assert f_res.json()["total"] >= 1
