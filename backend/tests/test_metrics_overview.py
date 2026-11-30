from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.main import app
from app.services.metrics_service import compute_overview_metrics_db
from tests.conftest import DEFAULT_TEST_WS_ID
from tests.db_seed import (
    db,
    seed_findings,
    seed_realistic_findings,
    seed_scan_run,
    seed_workspace,
    make_id,
    utcnow,
)

SLA_TARGETS = {"kev": 7, "P0_CRITICAL": 7, "P1_HIGH": 14, "P2_MEDIUM": 30, "P3_LOW": 90}


def _finding(
    label: str,
    *,
    status: str,
    priority_band: str,
    is_kev: bool,
    age_days: int,
    resolved_age_days: int | None,
    now: datetime,
    risk_score: float = 80.0,
) -> dict:
    first = now - timedelta(days=age_days)
    resolved = now - timedelta(days=resolved_age_days) if resolved_age_days is not None else None
    return dict(
        finding_id=make_id(f"metrics.finding.{label}"),
        service_name="tollgate-api",
        scanner_name="trivy",
        category="sca",
        triage_status=status,
        priority_band=priority_band,
        in_kev=is_kev,
        risk_score=risk_score,
        cvss_score=8.0,
        epss_score=0.5,
        first_seen_at=first,
        last_seen_at=now,
        sla_due_at=first + timedelta(days=7),
        resolved_at=resolved,
    )


async def _seed_rows(findings: list[dict], runs: list[dict] | None = None) -> None:
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_findings(session, DEFAULT_TEST_WS_ID, findings)
        for run in runs or []:
            await seed_scan_run(session, DEFAULT_TEST_WS_ID, **run)
        await session.commit()


@pytest.mark.asyncio
async def test_mttr_excludes_fp_and_risk_accepted_and_returns_null_when_empty():
    now = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    findings = [
        # resolved critical: 4d and 6d -> mean/median 5.0, SLA target 7d -> met
        _finding("1", status="resolved", priority_band="P0_CRITICAL", is_kev=False, age_days=10, resolved_age_days=6, now=now),
        _finding("2", status="resolved", priority_band="P0_CRITICAL", is_kev=False, age_days=12, resolved_age_days=6, now=now),
        # FP + risk_accepted KEV findings are NOT remediation samples
        _finding("3", status="false_positive", priority_band="P0_CRITICAL", is_kev=True, age_days=1, resolved_age_days=0, now=now),
        _finding("4", status="risk_accepted", priority_band="P0_CRITICAL", is_kev=True, age_days=2, resolved_age_days=1, now=now),
    ]
    await _seed_rows(findings)

    async with db() as session:
        out = await compute_overview_metrics_db(
            session, workspace_id=DEFAULT_TEST_WS_ID, window="30d", now=now
        )

    assert out["mttr"]["critical"]["count"] == 2
    assert out["mttr"]["critical"]["mean_days"] == 5.0
    assert out["mttr"]["critical"]["median_days"] == 5.0
    assert out["mttr"]["critical"]["sla_target_days"] == SLA_TARGETS["P0_CRITICAL"]
    assert out["mttr"]["critical"]["sla_met"] is True
    # No resolved KEV (only FP + risk_accepted) -> MUST be None, never 0
    assert out["mttr"]["kev"]["count"] == 0
    assert out["mttr"]["kev"]["mean_days"] is None
    assert out["mttr"]["kev"]["sla_met"] is None


@pytest.mark.asyncio
async def test_gate_pass_rate_delta_burndown_and_age_buckets():
    now = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
    findings = [
        # 0_7d
        _finding("a", status="open", priority_band="P0_CRITICAL", is_kev=True, age_days=3, resolved_age_days=None, now=now, risk_score=90.0),
        # 8_30d
        _finding("b", status="open", priority_band="P1_HIGH", is_kev=False, age_days=15, resolved_age_days=None, now=now, risk_score=70.0),
        # 31_90d
        _finding("c", status="in_progress", priority_band="P2_MEDIUM", is_kev=False, age_days=45, resolved_age_days=None, now=now, risk_score=50.0),
        # 90_plus_d
        _finding("d", status="open", priority_band="P3_LOW", is_kev=False, age_days=120, resolved_age_days=None, now=now, risk_score=30.0),
        # 90_plus_d risk-accepted
        _finding("e", status="risk_accepted", priority_band="P1_HIGH", is_kev=False, age_days=120, resolved_age_days=None, now=now, risk_score=20.0),
        # resolved -> not part of the open backlog
        _finding("f", status="resolved", priority_band="P1_HIGH", is_kev=False, age_days=10, resolved_age_days=2, now=now, risk_score=60.0),
    ]
    runs = [
        dict(run_id=make_id("metrics.run.r1"), gate_decision="PASS", blocking_reasons=[], commit_sha="aaa", started_at=now - timedelta(days=2)),
        dict(run_id=make_id("metrics.run.r2"), gate_decision="FAIL", blocking_reasons=["KEV active"], commit_sha="bbb", started_at=now - timedelta(days=5)),
        dict(run_id=make_id("metrics.run.r3"), gate_decision="FAIL", blocking_reasons=["KEV active"], commit_sha="ccc", started_at=now - timedelta(days=40)),
    ]
    await _seed_rows(findings, runs)

    async with db() as session:
        out = await compute_overview_metrics_db(
            session, workspace_id=DEFAULT_TEST_WS_ID, window="30d", now=now
        )

    assert out["policy_gate"]["total_runs"] == 2
    assert out["policy_gate"]["pass_pct"] == 50.0
    assert out["policy_gate"]["pass_rate_delta_pct"] == 50.0  # 50% vs 0% in the prior window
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
    async with db() as session:
        await seed_workspace(session, DEFAULT_TEST_WS_ID)
        await seed_realistic_findings(session, DEFAULT_TEST_WS_ID)
        now = utcnow()
        for idx, decision in enumerate(["PASS", "FAIL", "WARN", "PASS", "FAIL"], start=1):
            await seed_scan_run(
                session,
                DEFAULT_TEST_WS_ID,
                run_id=make_id(f"metrics.recent_run.{idx}"),
                gate_decision=decision,
                blocking_reasons=["KEV active"] if decision == "FAIL" else [],
                commit_sha=f"sha{idx}",
                started_at=now - timedelta(days=idx),
            )
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", cookies=owner_cookies) as client:
        res = await client.get("/api/v1/metrics/overview", params={"window": "30d"})
        assert res.status_code == 200
        body = res.json()
        assert body["window"] == "30d"
        assert len(body["age_buckets"]) == 4
        assert len(body["recent_gate_runs"]) == 5

        scoped = await client.get(
            "/api/v1/metrics/overview", params={"window": "90d", "service_id": "svc-not-there"}
        )
        assert scoped.status_code == 200
        assert scoped.json()["window"] == "90d"
        assert scoped.json()["service_id"] == "svc-not-there"

        f_res = await client.get("/api/v1/findings", params={"age_bucket": "8_30d"})
        assert f_res.status_code == 200
        assert f_res.json()["total"] >= 1
