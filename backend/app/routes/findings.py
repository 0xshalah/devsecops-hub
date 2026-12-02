import csv
import io
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, ensure_permission, require_any_permission, require_permission
from app.services.findings_service import (
    export_findings_rows,
    get_finding_detail_db,
    list_findings_db,
    triage_finding_db,
)
from app.services.records_service import archive_records

router = APIRouter(prefix="/api/v1", tags=["findings"])


class BulkTriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=200)
    status: Literal["open", "in_progress", "resolved", "false_positive", "risk_accepted"]
    triage_reason: str | None = Field(default=None, max_length=1000)
    risk_accepted_until: datetime | None = None
    assigned_to: str | None = Field(default=None, max_length=64)


class TriagePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "in_progress", "resolved", "false_positive", "risk_accepted"]
    triage_reason: str | None = Field(default=None, max_length=1000)
    risk_accepted_until: datetime | None = None
    assigned_to: str | None = Field(default=None, max_length=64)


@router.get("/findings")
async def list_findings(
    q: str | None = Query(default=None, max_length=200),
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    kev_only: bool = Query(default=False),
    sla_overdue: bool = Query(default=False),
    service_id: str | None = Query(default=None),
    scanner_name: str | None = Query(default=None),
    min_epss: float | None = Query(default=None, ge=0.0, le=1.0),
    age_bucket: Literal["0_7d", "8_30d", "31_90d", "90_plus_d"] | None = Query(default=None),
    assigned_to: str | None = Query(default=None, max_length=64),
    sort: Literal["risk", "epss", "cvss", "newest", "oldest", "sla", "severity"] = Query(default="risk"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.FINDINGS_READ)),
) -> dict[str, Any]:
    return await list_findings_db(
        db,
        workspace_id=ctx.workspace_id,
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
        page=page,
        page_size=page_size,
        sort=sort,
    )


@router.post("/findings/bulk-triage")
async def bulk_triage_findings(
    req: BulkTriageRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.FINDINGS_TRIAGE_FIX, Permission.FINDINGS_TRIAGE_RISK)
    ),
) -> dict[str, Any]:
    """Apply one triage decision to many findings. Per-finding failures are reported, not fatal."""
    if req.status in {"false_positive", "risk_accepted"}:
        ensure_permission(ctx, Permission.FINDINGS_TRIAGE_RISK)
    else:
        ensure_permission(ctx, Permission.FINDINGS_TRIAGE_FIX)

    updated: list[str] = []
    failed: list[dict[str, str]] = []
    for finding_id in req.ids:
        try:
            await triage_finding_db(
                db,
                workspace_id=ctx.workspace_id,
                finding_id=finding_id,
                new_status=req.status,
                reason=req.triage_reason,
                risk_accepted_until=req.risk_accepted_until,
                assigned_to=req.assigned_to,
                actor_id=str(ctx.user.id),
                actor_email=ctx.user.email,
            )
            updated.append(finding_id)
        except HTTPException as exc:
            await db.rollback()
            failed.append({"id": finding_id, "detail": str(exc.detail)})

    return {"updated": updated, "failed": failed, "updated_count": len(updated)}


@router.get("/findings/export")
async def export_findings(
    q: str | None = Query(default=None, max_length=200),
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    kev_only: bool = Query(default=False),
    sla_overdue: bool = Query(default=False),
    service_id: str | None = Query(default=None),
    scanner_name: str | None = Query(default=None),
    min_epss: float | None = Query(default=None, ge=0.0, le=1.0),
    age_bucket: Literal["0_7d", "8_30d", "31_90d", "90_plus_d"] | None = Query(default=None),
    assigned_to: str | None = Query(default=None, max_length=64),
    sort: Literal["risk", "epss", "cvss", "newest", "oldest", "sla", "severity"] = Query(default="risk"),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.FINDINGS_READ)),
) -> Response:
    """CSV of exactly the rows the dashboard would show for the same filters."""
    rows = await export_findings_rows(
        db,
        workspace_id=ctx.workspace_id,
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
        sort=sort,
    )
    columns = [
        "id",
        "service_name",
        "scanner_name",
        "rule_id",
        "title",
        "severity",
        "priority_band",
        "cve_id",
        "cvss_score",
        "epss_score",
        "in_kev",
        "risk_score",
        "triage_status",
        "first_seen_at",
        "sla_due_at",
    ]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row.get(c) is None else row.get(c) for c in columns])
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="findings-{stamp}.csv"'},
    )


@router.get("/findings/{finding_id}")
async def get_finding_detail(
    finding_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.FINDINGS_READ)),
) -> dict[str, Any]:
    return await get_finding_detail_db(db, workspace_id=ctx.workspace_id, finding_id=finding_id)


@router.delete("/findings/{finding_id}")
async def archive_finding(
    finding_id: str,
    reason: str | None = Query(default=None, max_length=500),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    result = await archive_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type="finding",
        ids=[finding_id],
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        reason=reason,
    )
    if result["count"] == 0 and finding_id in result["missing"]:
        raise HTTPException(status_code=404, detail="Finding not found")
    return {"status": "archived", "finding_id": finding_id, **result}


@router.patch("/findings/{finding_id}/triage")
async def triage_finding(
    finding_id: str,
    req: TriagePatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.FINDINGS_TRIAGE_FIX, Permission.FINDINGS_TRIAGE_RISK)
    ),
) -> dict[str, Any]:
    if req.status in {"false_positive", "risk_accepted"}:
        ensure_permission(ctx, Permission.FINDINGS_TRIAGE_RISK)
    else:
        ensure_permission(ctx, Permission.FINDINGS_TRIAGE_FIX)

    return await triage_finding_db(
        db,
        workspace_id=ctx.workspace_id,
        finding_id=finding_id,
        new_status=req.status,
        reason=req.triage_reason,
        risk_accepted_until=req.risk_accepted_until,
        assigned_to=req.assigned_to,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
