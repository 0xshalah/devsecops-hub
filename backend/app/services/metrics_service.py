from collections import Counter
from datetime import datetime, timedelta, timezone
import math
from typing import Any

from sqlalchemy import and_, case, desc, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import Finding, ScanRun, Service
from app.services.settings_service import get_or_create_workspace_settings, utcnow

WINDOW_DAYS = {"30d": 30, "90d": 90, "180d": 180}
ACTIVE_STATUSES = ("open", "in_progress")
AGE_BUCKETS = ("0_7d", "8_30d", "31_90d", "90_plus_d")
BAND_TO_TIER = {
    "P0_CRITICAL": "critical",
    "P1_HIGH": "high",
    "P2_MEDIUM": "medium",
    "P3_LOW": "low",
}


def _is_postgres(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _empty_mttr_tier(target_days: int) -> dict[str, Any]:
    return {
        "count": 0,
        "mean_days": None,
        "median_days": None,
        "p90_days": None,
        "sla_target_days": target_days,
        "sla_met": None,
    }


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    idx = (len(sorted_vals) - 1) * pct
    lo, hi = math.floor(idx), math.ceil(idx)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)


async def _query_summary(
    db: AsyncSession, workspace_id: str, service_id: str | None, now: datetime
) -> dict[str, int]:
    soon_cutoff = now + timedelta(days=7)
    base_cond = [Finding.workspace_id == workspace_id, Finding.deleted_at.is_(None)]
    if service_id:
        base_cond.append(Finding.service_id == service_id)

    is_active = Finding.triage_status.in_(ACTIVE_STATUSES)
    is_ra_active = and_(
        Finding.triage_status == "risk_accepted",
        or_(Finding.risk_accepted_until.is_(None), Finding.risk_accepted_until > now),
    )
    is_ra_soon = and_(
        is_ra_active,
        Finding.risk_accepted_until.is_not(None),
        Finding.risk_accepted_until <= soon_cutoff,
    )
    is_overdue = and_(is_active, Finding.sla_due_at.is_not(None), Finding.sla_due_at < now)

    stmt = select(
        func.coalesce(func.sum(case((is_active, 1), else_=0)), 0).label("open_total"),
        func.coalesce(func.sum(case((and_(is_active, Finding.in_kev.is_(True)), 1), else_=0)), 0).label("open_kev_count"),
        func.coalesce(func.sum(case((is_overdue, 1), else_=0)), 0).label("sla_overdue_count"),
        func.coalesce(func.sum(case((is_ra_active, 1), else_=0)), 0).label("risk_accepted_active_count"),
        func.coalesce(func.sum(case((is_ra_soon, 1), else_=0)), 0).label("risk_accepted_expiring_soon_count"),
    ).where(*base_cond)
    row = (await db.execute(stmt)).one()
    return {
        "open_total": int(row.open_total or 0),
        "open_kev_count": int(row.open_kev_count or 0),
        "sla_overdue_count": int(row.sla_overdue_count or 0),
        "risk_accepted_active_count": int(row.risk_accepted_active_count or 0),
        "risk_accepted_expiring_soon_count": int(row.risk_accepted_expiring_soon_count or 0),
    }


async def _query_mttr(
    db: AsyncSession,
    workspace_id: str,
    service_id: str | None,
    sla_targets: dict[str, int],
    start: datetime,
    now: datetime,
) -> dict[str, Any]:
    targets = {
        "kev": int(sla_targets.get("kev", 7)),
        "critical": int(sla_targets.get("P0_CRITICAL", 7)),
        "high": int(sla_targets.get("P1_HIGH", 14)),
        "medium": int(sla_targets.get("P2_MEDIUM", 30)),
        "low": int(sla_targets.get("P3_LOW", 90)),
    }
    result: dict[str, Any] = {t: _empty_mttr_tier(targets[t]) for t in targets}

    if _is_postgres(db):
        svc_filter = "AND service_id = CAST(:service_id AS uuid)" if service_id else ""
        params: dict[str, Any] = {"wid": workspace_id, "start": start, "now": now}
        if service_id:
            params["service_id"] = service_id

        tier_sql = text(
            f"""
            SELECT
                priority_band,
                COUNT(*) AS cnt,
                AVG(GREATEST(0.0, EXTRACT(EPOCH FROM (resolved_at - first_seen_at)) / 86400.0)) AS mean_d,
                percentile_cont(0.5) WITHIN GROUP (ORDER BY GREATEST(0.0, EXTRACT(EPOCH FROM (resolved_at - first_seen_at)) / 86400.0)) AS med_d,
                percentile_cont(0.9) WITHIN GROUP (ORDER BY GREATEST(0.0, EXTRACT(EPOCH FROM (resolved_at - first_seen_at)) / 86400.0)) AS p90_d
            FROM public.findings
            WHERE workspace_id = CAST(:wid AS uuid)
              AND deleted_at IS NULL
              AND triage_status = 'resolved'
              AND resolved_at IS NOT NULL
              AND resolved_at >= :start AND resolved_at <= :now
              {svc_filter}
            GROUP BY priority_band
            """
        )
        for row in (await db.execute(tier_sql, params)).all():
            tier = BAND_TO_TIER.get(row.priority_band, "low")
            mean_d = round(float(row.mean_d), 2)
            result[tier] = {
                "count": int(row.cnt),
                "mean_days": mean_d,
                "median_days": round(float(row.med_d), 2),
                "p90_days": round(float(row.p90_d), 2),
                "sla_target_days": targets[tier],
                "sla_met": mean_d <= targets[tier],
            }

        kev_sql = text(
            f"""
            SELECT
                COUNT(*) AS cnt,
                AVG(GREATEST(0.0, EXTRACT(EPOCH FROM (resolved_at - first_seen_at)) / 86400.0)) AS mean_d,
                percentile_cont(0.5) WITHIN GROUP (ORDER BY GREATEST(0.0, EXTRACT(EPOCH FROM (resolved_at - first_seen_at)) / 86400.0)) AS med_d,
                percentile_cont(0.9) WITHIN GROUP (ORDER BY GREATEST(0.0, EXTRACT(EPOCH FROM (resolved_at - first_seen_at)) / 86400.0)) AS p90_d
            FROM public.findings
            WHERE workspace_id = CAST(:wid AS uuid)
              AND deleted_at IS NULL
              AND triage_status = 'resolved'
              AND in_kev = true
              AND resolved_at IS NOT NULL
              AND resolved_at >= :start AND resolved_at <= :now
              {svc_filter}
            """
        )
        krow = (await db.execute(kev_sql, params)).first()
        if krow and int(krow.cnt or 0) > 0:
            mean_d = round(float(krow.mean_d), 2)
            result["kev"] = {
                "count": int(krow.cnt),
                "mean_days": mean_d,
                "median_days": round(float(krow.med_d), 2),
                "p90_days": round(float(krow.p90_d), 2),
                "sla_target_days": targets["kev"],
                "sla_met": mean_d <= targets["kev"],
            }
        return result

    # SQLite fallback for local pytest (fetches only resolved durations in window)
    conds = [
        Finding.workspace_id == workspace_id,
        Finding.triage_status == "resolved",
        Finding.resolved_at.is_not(None),
        Finding.resolved_at >= start,
        Finding.resolved_at <= now,
        Finding.deleted_at.is_(None),
    ]
    if service_id:
        conds.append(Finding.service_id == service_id)
    rows = (
        await db.execute(
            select(Finding.priority_band, Finding.in_kev, Finding.first_seen_at, Finding.resolved_at).where(*conds)
        )
    ).all()
    buckets: dict[str, list[float]] = {k: [] for k in targets}
    for band, in_kev, first_seen, resolved_at in rows:
        fs = first_seen if first_seen.tzinfo else first_seen.replace(tzinfo=timezone.utc)
        ra = resolved_at if resolved_at.tzinfo else resolved_at.replace(tzinfo=timezone.utc)
        days = max(0.0, (ra - fs).total_seconds() / 86400.0)
        buckets[BAND_TO_TIER.get(band, "low")].append(days)
        if in_kev:
            buckets["kev"].append(days)
    for tier, vals in buckets.items():
        if vals:
            svals = sorted(vals)
            mean_d = round(sum(svals) / len(svals), 2)
            result[tier] = {
                "count": len(svals),
                "mean_days": mean_d,
                "median_days": round(_percentile(svals, 0.5), 2),
                "p90_days": round(_percentile(svals, 0.9), 2),
                "sla_target_days": targets[tier],
                "sla_met": mean_d <= targets[tier],
            }
    return result


async def _query_policy_gate_stats(
    db: AsyncSession, workspace_id: str, service_id: str | None, days: int, now: datetime
) -> dict[str, Any]:
    cur_start = now - timedelta(days=days)
    prev_start = now - timedelta(days=days * 2)
    base = [ScanRun.workspace_id == workspace_id, ScanRun.deleted_at.is_(None)]
    if service_id:
        base.append(ScanRun.service_id == service_id)

    cur_rows = (
        await db.execute(
            select(ScanRun.gate_decision, func.count(ScanRun.id))
            .where(*base, ScanRun.started_at >= cur_start, ScanRun.started_at <= now)
            .group_by(ScanRun.gate_decision)
        )
    ).all()
    cur_counts = {str(d or "").upper(): int(c) for d, c in cur_rows}
    total = sum(cur_counts.values())
    p_cnt = cur_counts.get("PASS", 0)
    w_cnt = cur_counts.get("WARN", 0)
    f_cnt = cur_counts.get("FAIL", 0)
    pass_pct = round((p_cnt / total) * 100.0, 1) if total else None

    prev_rows = (
        await db.execute(
            select(ScanRun.gate_decision, func.count(ScanRun.id))
            .where(*base, ScanRun.started_at >= prev_start, ScanRun.started_at < cur_start)
            .group_by(ScanRun.gate_decision)
        )
    ).all()
    prev_counts = {str(d or "").upper(): int(c) for d, c in prev_rows}
    prev_total = sum(prev_counts.values())
    prev_pct = round((prev_counts.get("PASS", 0) / prev_total) * 100.0, 1) if prev_total else None
    delta = round(pass_pct - prev_pct, 1) if (pass_pct is not None and prev_pct is not None) else None

    reason_rows = (
        await db.execute(
            select(ScanRun.blocking_reasons)
            .where(
                *base,
                ScanRun.started_at >= cur_start,
                ScanRun.started_at <= now,
                ScanRun.gate_decision == "FAIL",
            )
        )
    ).scalars().all()
    reason_counts = Counter(reason for reasons in reason_rows for reason in (reasons or []))
    return {
        "total_runs": total,
        "pass_pct": pass_pct,
        "warn_pct": round((w_cnt / total) * 100.0, 1) if total else None,
        "fail_pct": round((f_cnt / total) * 100.0, 1) if total else None,
        "pass_rate_delta_pct": delta,
        "top_block_reasons": [{"reason": k, "count": v} for k, v in reason_counts.most_common(5)],
    }


async def _query_burndown(
    db: AsyncSession, workspace_id: str, service_id: str | None, days: int, now: datetime
) -> list[dict[str, Any]]:
    weeks = max(4, math.ceil(days / 7))
    base = [Finding.workspace_id == workspace_id, Finding.deleted_at.is_(None)]
    if service_id:
        base.append(Finding.service_id == service_id)

    windows: list[tuple[datetime, datetime]] = []
    cols = []
    for idx, i in enumerate(range(weeks - 1, -1, -1)):
        w_end = now - timedelta(days=i * 7)
        w_start = w_end - timedelta(days=7)
        windows.append((w_start, w_end))
        cols.extend(
            [
                func.coalesce(
                    func.sum(case((and_(Finding.first_seen_at > w_start, Finding.first_seen_at <= w_end), 1), else_=0)),
                    0,
                ).label(f"new_{idx}"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    Finding.triage_status == "resolved",
                                    Finding.resolved_at.is_not(None),
                                    Finding.resolved_at > w_start,
                                    Finding.resolved_at <= w_end,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label(f"res_{idx}"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    Finding.first_seen_at <= w_end,
                                    Finding.triage_status.notin_(["false_positive", "risk_accepted"]),
                                    or_(Finding.resolved_at.is_(None), Finding.resolved_at > w_end),
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label(f"open_{idx}"),
            ]
        )

    row = (await db.execute(select(*cols).where(*base))).one()
    return [
        {
            "week_start": w_start.date().isoformat(),
            "new_findings": int(getattr(row, f"new_{idx}") or 0),
            "resolved_findings": int(getattr(row, f"res_{idx}") or 0),
            "net_open_backlog": int(getattr(row, f"open_{idx}") or 0),
        }
        for idx, (w_start, _w_end) in enumerate(windows)
    ]


async def _query_age_buckets(
    db: AsyncSession, workspace_id: str, service_id: str | None, now: datetime
) -> list[dict[str, Any]]:
    d7 = now - timedelta(days=7)
    d30 = now - timedelta(days=30)
    d90 = now - timedelta(days=90)
    bucket_expr = case(
        (Finding.first_seen_at >= d7, "0_7d"),
        (Finding.first_seen_at >= d30, "8_30d"),
        (Finding.first_seen_at >= d90, "31_90d"),
        else_="90_plus_d",
    ).label("bucket")

    is_active = Finding.triage_status.in_(ACTIVE_STATUSES)
    base = [Finding.workspace_id == workspace_id, Finding.deleted_at.is_(None)]
    if service_id:
        base.append(Finding.service_id == service_id)

    stmt = (
        select(
            bucket_expr,
            func.coalesce(func.sum(case((and_(is_active, Finding.priority_band == "P0_CRITICAL"), 1), else_=0)), 0).label("critical"),
            func.coalesce(func.sum(case((and_(is_active, Finding.priority_band == "P1_HIGH"), 1), else_=0)), 0).label("high"),
            func.coalesce(func.sum(case((and_(is_active, Finding.priority_band == "P2_MEDIUM"), 1), else_=0)), 0).label("medium"),
            func.coalesce(func.sum(case((and_(is_active, Finding.priority_band == "P3_LOW"), 1), else_=0)), 0).label("low"),
            func.coalesce(func.sum(case((Finding.triage_status == "risk_accepted", 1), else_=0)), 0).label("risk_accepted"),
        )
        .where(*base)
        .group_by(bucket_expr)
    )
    grid = {b: {"bucket": b, "critical": 0, "high": 0, "medium": 0, "low": 0, "risk_accepted": 0} for b in AGE_BUCKETS}
    for row in (await db.execute(stmt)).all():
        if row.bucket in grid:
            grid[row.bucket] = {
                "bucket": row.bucket,
                "critical": int(row.critical or 0),
                "high": int(row.high or 0),
                "medium": int(row.medium or 0),
                "low": int(row.low or 0),
                "risk_accepted": int(row.risk_accepted or 0),
            }
    return [grid[b] for b in AGE_BUCKETS]


async def _query_top_at_risk_services(
    db: AsyncSession, workspace_id: str, service_id: str | None
) -> list[dict[str, Any]]:
    base = [
        Finding.workspace_id == workspace_id,
        Finding.deleted_at.is_(None),
        Finding.triage_status.in_(ACTIVE_STATUSES),
        Service.deleted_at.is_(None),
    ]
    if service_id:
        base.append(Finding.service_id == service_id)

    kev_count_expr = func.coalesce(func.sum(case((Finding.in_kev.is_(True), 1), else_=0)), 0).label("kev_count")
    max_risk_expr = func.coalesce(func.max(Finding.risk_score), 0.0).label("max_risk_score")
    open_count_expr = func.count(Finding.id).label("open_count")

    stmt = (
        select(Service.id, Service.name, open_count_expr, kev_count_expr, max_risk_expr)
        .join(Service, Service.id == Finding.service_id)
        .where(*base)
        .group_by(Service.id, Service.name)
        .order_by(desc(kev_count_expr), desc(max_risk_expr), desc(open_count_expr))
        .limit(5)
    )
    return [
        {
            "service_id": r.id,
            "service_name": r.name,
            "open_count": int(r.open_count or 0),
            "kev_count": int(r.kev_count or 0),
            "max_risk_score": round(float(r.max_risk_score or 0.0), 2),
        }
        for r in (await db.execute(stmt)).all()
    ]


async def _query_recent_gate_runs(
    db: AsyncSession, workspace_id: str, service_id: str | None
) -> list[dict[str, Any]]:
    base = [
        ScanRun.workspace_id == workspace_id,
        ScanRun.deleted_at.is_(None),
        Service.deleted_at.is_(None),
    ]
    if service_id:
        base.append(ScanRun.service_id == service_id)

    stmt = (
        select(ScanRun, Service.name.label("service_name"))
        .join(Service, Service.id == ScanRun.service_id)
        .where(*base)
        .order_by(desc(ScanRun.started_at))
        .limit(5)
    )
    return [
        {
            "id": run.id,
            "service_id": run.service_id,
            "service_name": svc_name,
            "git_sha": run.commit_sha or "",
            "branch": run.branch or "main",
            "gate_decision": run.gate_decision or "PASS",
            "started_at": run.started_at.isoformat() if run.started_at else None,
        }
        for run, svc_name in (await db.execute(stmt)).all()
    ]


async def compute_overview_metrics_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    window: str = "30d",
    service_id: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = utcnow() if now is None else now
    days = WINDOW_DAYS.get(window, 30)
    start = current - timedelta(days=days)

    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    sla_targets = dict(ws_settings.sla_targets_days or {})

    return {
        "window": window,
        "service_id": service_id,
        "summary": await _query_summary(db, workspace_id, service_id, current),
        "mttr": await _query_mttr(db, workspace_id, service_id, sla_targets, start, current),
        "policy_gate": await _query_policy_gate_stats(db, workspace_id, service_id, days, current),
        "burndown": await _query_burndown(db, workspace_id, service_id, days, current),
        "age_buckets": await _query_age_buckets(db, workspace_id, service_id, current),
        "top_at_risk_services": await _query_top_at_risk_services(db, workspace_id, service_id),
        "recent_gate_runs": await _query_recent_gate_runs(db, workspace_id, service_id),
    }
