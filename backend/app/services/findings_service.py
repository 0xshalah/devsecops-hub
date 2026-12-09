from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import and_, asc, case, desc, func, nulls_last, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.models.domain import Finding, Service
from app.services.audit_service import append_audit_log, list_audit_logs
from app.services.realtime_service import emit_many
from app.services.rbvm import EXPOSURE_WEIGHTS
from app.services.settings_service import get_or_create_workspace_settings, utcnow

VALID_STATUSES = {"open", "in_progress", "resolved", "false_positive", "risk_accepted"}
SEVERITY_TO_BAND = {
    "critical": "P0_CRITICAL",
    "high": "P1_HIGH",
    "medium": "P2_MEDIUM",
    "low": "P3_LOW",
}
BAND_TO_SEVERITY = {v: k for k, v in SEVERITY_TO_BAND.items()}


def _is_sla_overdue(rec: Finding, now: datetime) -> bool:
    if rec.triage_status in {"resolved", "fixed", "false_positive", "risk_accepted"} or rec.sla_due_at is None:
        return False
    due = rec.sla_due_at if rec.sla_due_at.tzinfo else rec.sla_due_at.replace(tzinfo=timezone.utc)
    return now > due


def serialize_finding_summary(rec: Finding, service: Service, now: datetime | None = None) -> dict[str, Any]:
    current = utcnow() if now is None else now
    return {
        "id": rec.id,
        "service_id": rec.service_id,
        "service_name": service.name,
        "exposure": service.exposure,
        "scanner_name": rec.scanner_name,
        "category": rec.category,
        "rule_id": rec.rule_id,
        "title": rec.title,
        "file_path": rec.file_path,
        "start_line": rec.start_line,
        "cve_id": rec.cve_id,
        "cwe_id": rec.cwe_id,
        "owasp_category": rec.owasp_category,
        "cvss_score": float(rec.cvss_score or 0.0),
        "epss_score": float(rec.epss_score or 0.0),
        "is_kev": bool(rec.in_kev),
        "composite_risk_score": float(rec.risk_score or 0.0),
        "priority_band": rec.priority_band,
        "status": rec.triage_status,
        "first_seen_at": rec.first_seen_at.isoformat() if rec.first_seen_at else None,
        "last_seen_at": rec.last_seen_at.isoformat() if rec.last_seen_at else None,
        "sla_due_at": rec.sla_due_at.isoformat() if rec.sla_due_at else None,
        "sla_overdue": _is_sla_overdue(rec, current),
        "resolved_at": rec.resolved_at.isoformat() if rec.resolved_at else None,
        "risk_accepted_until": rec.risk_accepted_until.isoformat() if rec.risk_accepted_until else None,
        "assigned_to": rec.assigned_to,
    }


def serialize_finding_detail(
    rec: Finding, service: Service, audit_trail: list[dict[str, Any]]
) -> dict[str, Any]:
    cvss = float(rec.cvss_score or 0.0)
    epss = float(rec.epss_score or 0.0)
    exp_weight = EXPOSURE_WEIGHTS.get(service.exposure, 0.75)
    return {
        **serialize_finding_summary(rec, service),
        "fingerprint": rec.fingerprint,
        "first_run_id": rec.first_scan_run_id,
        "last_run_id": rec.latest_scan_run_id,
        "snippet": rec.snippet,
        "remediation_hint": rec.remediation_hint,
        "triage_reason": rec.triage_reason,
        "rbvm_breakdown": {
            "cvss_component": round((cvss / 10.0) * 35.0, 2),
            "epss_component": round(epss * 30.0, 2),
            "kev_component": 25.0 if rec.in_kev else 0.0,
            "exposure_component": round(exp_weight * 15.0, 2),
        },
        "audit_trail": audit_trail,
    }


def _age_bucket_condition(age_bucket: str, now: datetime):
    d7 = now - timedelta(days=7)
    d30 = now - timedelta(days=30)
    d90 = now - timedelta(days=90)
    if age_bucket == "0_7d":
        return Finding.first_seen_at >= d7
    if age_bucket == "8_30d":
        return and_(Finding.first_seen_at < d7, Finding.first_seen_at >= d30)
    if age_bucket == "31_90d":
        return and_(Finding.first_seen_at < d30, Finding.first_seen_at >= d90)
    return Finding.first_seen_at < d90


_SEVERITY_RANK = case(
    (Finding.priority_band == "P0_CRITICAL", 0),
    (Finding.priority_band == "P1_HIGH", 1),
    (Finding.priority_band == "P2_MEDIUM", 2),
    (Finding.priority_band == "P3_LOW", 3),
    else_=9,
)

_ALLOWED_SORTS = {"risk", "epss", "cvss", "newest", "oldest", "sla", "severity"}


def _finding_order(sort: str) -> list[Any]:
    """Server-side ordering: a page only holds a slice, so sorting has to happen in SQL."""
    key = (sort or "risk").lower()
    if key not in _ALLOWED_SORTS:
        key = "risk"
    if key == "epss":
        return [desc(Finding.epss_score), desc(Finding.risk_score)]
    if key == "cvss":
        return [desc(Finding.cvss_score), desc(Finding.risk_score)]
    if key == "newest":
        return [desc(Finding.first_seen_at), desc(Finding.risk_score)]
    if key == "oldest":
        return [asc(Finding.first_seen_at), desc(Finding.risk_score)]
    if key == "sla":
        return [nulls_last(asc(Finding.sla_due_at)), desc(Finding.risk_score)]
    if key == "severity":
        return [asc(_SEVERITY_RANK), desc(Finding.risk_score)]
    return [desc(Finding.risk_score), desc(Finding.epss_score), desc(Finding.cvss_score)]


def _finding_conditions(
    *,
    workspace_id: str,
    q: str | None,
    status: str | None,
    severity: str | None,
    kev_only: bool,
    sla_overdue: bool,
    service_id: str | None,
    scanner_name: str | None,
    min_epss: float | None,
    age_bucket: str | None,
    assigned_to: str | None,
    now: Any,
) -> list[Any]:
    """Every filter used by both the list endpoint and the CSV export lives here."""
    conditions: list[Any] = [
        Finding.workspace_id == workspace_id,
        Finding.deleted_at.is_(None),
        Service.deleted_at.is_(None),
    ]

    if assigned_to:
        conditions.append(Finding.assigned_to == assigned_to)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                Finding.cve_id.ilike(pattern),
                Finding.rule_id.ilike(pattern),
                Finding.title.ilike(pattern),
                Finding.file_path.ilike(pattern),
                Service.name.ilike(pattern),
            )
        )
    if status:
        conditions.append(Finding.triage_status == status)
    if severity:
        band = SEVERITY_TO_BAND.get(severity.lower(), severity)
        conditions.append(or_(Finding.priority_band == band, Finding.severity == severity.lower()))
    if kev_only:
        conditions.append(Finding.in_kev.is_(True))
    if sla_overdue:
        conditions.append(
            and_(
                Finding.triage_status.notin_(["resolved", "fixed", "false_positive", "risk_accepted"]),
                Finding.sla_due_at.is_not(None),
                Finding.sla_due_at < now,
            )
        )
    if service_id:
        conditions.append(Finding.service_id == service_id)
    if scanner_name:
        conditions.append(Finding.scanner_name == scanner_name.lower())
    if min_epss is not None:
        conditions.append(Finding.epss_score >= min_epss)
    if age_bucket:
        conditions.append(_age_bucket_condition(age_bucket, now))
    return conditions


async def list_findings_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    q: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    kev_only: bool = False,
    sla_overdue: bool = False,
    service_id: str | None = None,
    scanner_name: str | None = None,
    min_epss: float | None = None,
    age_bucket: str | None = None,
    assigned_to: str | None = None,
    page: int = 1,
    page_size: int = 20,
    sort: str = "risk",
) -> dict[str, Any]:
    now = utcnow()
    conditions = _finding_conditions(
        workspace_id=workspace_id,
        q=q,
        status=status,
        severity=severity,
        kev_only=kev_only,
        sla_overdue=sla_overdue,
        service_id=service_id,
        scanner_name=scanner_name,
        min_epss=min_epss,
        age_bucket=age_bucket,
        assigned_to=assigned_to,
        now=now,
    )

    base_join = (
        select(Finding, Service)
        .options(
            load_only(
                Finding.id,
                Finding.service_id,
                Finding.scanner_name,
                Finding.category,
                Finding.rule_id,
                Finding.title,
                Finding.file_path,
                Finding.start_line,
                Finding.cve_id,
                Finding.cwe_id,
                Finding.owasp_category,
                Finding.cvss_score,
                Finding.epss_score,
                Finding.in_kev,
                Finding.risk_score,
                Finding.priority_band,
                Finding.triage_status,
                Finding.first_seen_at,
                Finding.last_seen_at,
                Finding.sla_due_at,
                Finding.resolved_at,
                Finding.risk_accepted_until,
                Finding.assigned_to,
            )
        )
        .join(Service, Service.id == Finding.service_id)
        .where(*conditions)
    )

    count_stmt = select(func.count(Finding.id)).join(Service, Service.id == Finding.service_id).where(*conditions)
    total = int((await db.execute(count_stmt)).scalar() or 0)

    rows_stmt = (
        base_join.order_by(*_finding_order(sort))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(rows_stmt)).all()
    return {
        "items": [serialize_finding_summary(f, s, now) for f, s in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


async def get_finding_detail_db(
    db: AsyncSession, *, workspace_id: str, finding_id: str
) -> dict[str, Any]:
    stmt = (
        select(Finding, Service)
        .join(Service, Service.id == Finding.service_id)
        .where(
            Finding.id == finding_id,
            Finding.workspace_id == workspace_id,
            Finding.deleted_at.is_(None),
            Service.deleted_at.is_(None),
        )
    )
    pair = (await db.execute(stmt)).first()
    if pair is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    rec, svc = pair
    trail = await list_audit_logs(
        db, workspace_id=workspace_id, resource_type="finding", resource_id=finding_id
    )
    return serialize_finding_detail(rec, svc, trail)


async def triage_finding_db(
    db: AsyncSession,
    *,
    workspace_id: str,
    finding_id: str,
    new_status: str,
    reason: str | None,
    risk_accepted_until: datetime | None,
    actor_id: str | None,
    actor_email: str | None,
    actor_type: str = "human",
    assigned_to: str | None = None,
) -> dict[str, Any]:
    if new_status not in VALID_STATUSES:
        raise HTTPException(status_code=422, detail=f"Unsupported triage status: {new_status}")

    stmt = (
        select(Finding, Service)
        .join(Service, Service.id == Finding.service_id)
        .where(
            Finding.id == finding_id,
            Finding.workspace_id == workspace_id,
            Finding.deleted_at.is_(None),
            Service.deleted_at.is_(None),
        )
    )
    pair = (await db.execute(stmt)).first()
    if pair is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    rec, svc = pair

    ws_settings = await get_or_create_workspace_settings(db, workspace_id, commit=False)
    max_days = int(ws_settings.max_risk_acceptance_days or 90)
    now = utcnow()
    clean_reason = (reason or "").strip()

    if new_status in {"false_positive", "risk_accepted"} and not clean_reason:
        raise HTTPException(status_code=422, detail=f"triage_reason is required for status '{new_status}'")

    if new_status == "risk_accepted":
        if risk_accepted_until is None:
            raise HTTPException(status_code=422, detail="risk_accepted_until is required for status 'risk_accepted'")
        expires = (
            risk_accepted_until
            if risk_accepted_until.tzinfo
            else risk_accepted_until.replace(tzinfo=timezone.utc)
        )
        if expires <= now:
            raise HTTPException(status_code=422, detail="risk_accepted_until must be in the future")
        if expires > now + timedelta(days=max_days):
            raise HTTPException(
                status_code=422,
                detail=f"risk_accepted_until exceeds workspace max_risk_acceptance_days ({max_days}d)",
            )
        rec.risk_accepted_until = expires
    else:
        rec.risk_accepted_until = None

    old_status = rec.triage_status
    rec.triage_status = new_status
    rec.triage_reason = clean_reason or rec.triage_reason
    rec.assigned_to = (assigned_to or "").strip() or None
    if new_status == "resolved":
        rec.resolved_at = now
    elif new_status in {"open", "in_progress"}:
        rec.resolved_at = None
    rec.updated_at = now

    append_audit_log(
        db,
        workspace_id=workspace_id,
        action="finding.triaged",
        resource_type="finding",
        resource_id=rec.id,
        actor_id=actor_id,
        actor_type=actor_type,
        actor_email=actor_email,
        reason=clean_reason or None,
        metadata={
            "old_status": old_status,
            "new_status": new_status,
            "expires_at": rec.risk_accepted_until.isoformat() if rec.risk_accepted_until else None,
            "assigned_to": rec.assigned_to,
        },
    )
    sla_due = rec.sla_due_at
    if sla_due is not None and sla_due.tzinfo is None:
        sla_due = sla_due.replace(tzinfo=timezone.utc)
    sla_overdue = bool(sla_due is not None and new_status in {"open", "in_progress"} and sla_due < now)
    finding_payload = {
        "id": rec.id,
        "service_id": rec.service_id,
        "severity": rec.severity,
        "status": new_status,
        "old_status": old_status,
        "risk_score": round(float(rec.risk_score or 0.0), 2),
        "is_kev": bool(rec.in_kev),
        "sla_overdue": sla_overdue,
    }
    await emit_many(
        db,
        [
            {
                "workspace_id": workspace_id,
                "event_type": "finding.triaged",
                "resource_type": "finding",
                "resource_id": rec.id,
                "payload": finding_payload,
            },
            {
                "workspace_id": workspace_id,
                "event_type": "finding.updated",
                "resource_type": "finding",
                "resource_id": rec.id,
                "payload": finding_payload,
            },
            {
                "workspace_id": workspace_id,
                "event_type": "overview.changed",
                "resource_type": "overview",
                "resource_id": rec.id,
                "payload": {
                    "reason": "finding_triaged",
                    "service_id": rec.service_id,
                    "finding_id": rec.id,
                    "status": new_status,
                },
            },
        ],
    )
    await db.commit()
    await db.refresh(rec)
    trail = await list_audit_logs(
        db, workspace_id=workspace_id, resource_type="finding", resource_id=rec.id
    )
    return serialize_finding_detail(rec, svc, trail)


async def export_findings_rows(
    db: AsyncSession,
    *,
    workspace_id: str,
    q: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    kev_only: bool = False,
    sla_overdue: bool = False,
    service_id: str | None = None,
    scanner_name: str | None = None,
    min_epss: float | None = None,
    age_bucket: str | None = None,
    assigned_to: str | None = None,
    sort: str = "risk",
    limit: int = 5000,
) -> list[dict[str, Any]]:
    """Same filters as list_findings, but for the CSV export. One builder, so the file and the
    table can never disagree."""
    now = utcnow()
    conditions = _finding_conditions(
        workspace_id=workspace_id,
        q=q,
        status=status,
        severity=severity,
        kev_only=kev_only,
        sla_overdue=sla_overdue,
        service_id=service_id,
        scanner_name=scanner_name,
        min_epss=min_epss,
        age_bucket=age_bucket,
        assigned_to=assigned_to,
        now=now,
    )
    stmt = (
        select(Finding, Service)
        .join(Service, Service.id == Finding.service_id)
        .where(*conditions)
        .order_by(*_finding_order(sort))
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [serialize_finding_summary(f, s, now) for f, s in rows]
