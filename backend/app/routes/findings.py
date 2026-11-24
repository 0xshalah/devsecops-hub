from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, ensure_permission, require_any_permission, require_permission
from app.services.findings_service import (
    get_finding_detail_db,
    list_findings_db,
    triage_finding_db,
)

router = APIRouter(prefix="/api/v1", tags=["findings"])


class TriagePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "in_progress", "resolved", "false_positive", "risk_accepted"]
    triage_reason: str | None = Field(default=None, max_length=1000)
    risk_accepted_until: datetime | None = None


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
        page=page,
        page_size=page_size,
    )


@router.get("/findings/{finding_id}")
async def get_finding_detail(
    finding_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.FINDINGS_READ)),
) -> dict[str, Any]:
    return await get_finding_detail_db(db, workspace_id=ctx.workspace_id, finding_id=finding_id)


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
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
