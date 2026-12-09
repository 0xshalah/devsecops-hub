import re
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import Finding, ScanRun, Service
from app.services.audit_service import append_audit_log
from app.services.entitlement_service import enforce_service_quota
from app.services.realtime_service import emit_many
from app.services.records_service import archive_records, deletion_impact
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1", tags=["services"])

ExposureTier = Literal["internet_facing_prod", "internal_prod", "staging", "dev"]
_ACTIVE_TRIAGE_STATES = ("open", "in_progress")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "service"


class ServiceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    exposure_tier: ExposureTier = "internal_prod"
    repo_url: str | None = Field(default=None, max_length=500)
    default_branch: str = Field(default="main", min_length=1, max_length=128)
    owner_team: str | None = Field(default=None, max_length=120)


class ServicePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    exposure_tier: ExposureTier | None = None
    repo_url: str | None = Field(default=None, max_length=500)
    default_branch: str | None = Field(default=None, min_length=1, max_length=128)
    owner_team: str | None = Field(default=None, max_length=120)


def _serialize_service(
    svc: Service,
    *,
    open_findings_count: int = 0,
    open_kev_count: int = 0,
    last_scan_verdict: str | None = None,
    last_scan_at: str | None = None,
) -> dict[str, Any]:
    return {
        "id": svc.id,
        "workspace_id": svc.workspace_id,
        "name": svc.name,
        "slug": _slugify(svc.name),
        "exposure_tier": svc.exposure,
        "exposure": svc.exposure,
        "repo_url": svc.repo_url,
        "default_branch": svc.default_branch,
        "owner_team": svc.owner_team,
        "criticality": svc.criticality,
        "ci_connection_id": svc.ci_connection_id,
        "open_findings_count": open_findings_count,
        "open_kev_count": open_kev_count,
        "last_scan_verdict": last_scan_verdict,
        "last_scan_at": last_scan_at,
        "created_at": svc.created_at.isoformat() if svc.created_at else None,
        "updated_at": svc.updated_at.isoformat() if svc.updated_at else None,
    }


@router.get("/services")
async def list_services(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict[str, Any]:
    services = (
        await db.execute(
            select(Service)
            .where(Service.workspace_id == ctx.workspace_id, Service.deleted_at.is_(None))
            .order_by(Service.name.asc())
        )
    ).scalars().all()

    if not services:
        return {"items": []}

    # Lightweight finding counts per service
    finding_rows = (
        await db.execute(
            select(
                Finding.service_id,
                func.count(Finding.id).label("open_count"),
                func.sum(case((Finding.in_kev.is_(True), 1), else_=0)).label("kev_count"),
            )
            .where(
                Finding.workspace_id == ctx.workspace_id,
                Finding.deleted_at.is_(None),
                Finding.triage_status.in_(_ACTIVE_TRIAGE_STATES),
            )
            .group_by(Finding.service_id)
        )
    ).all()
    counts_by_svc: dict[str, tuple[int, int]] = {
        str(r.service_id): (int(r.open_count or 0), int(r.kev_count or 0))
        for r in finding_rows
    }

    # Latest scan run verdict per service via single window subquery (no full ScanRun JSONB fetch)
    ranked_runs = (
        select(
            ScanRun.service_id.label("service_id"),
            ScanRun.gate_decision.label("gate_decision"),
            ScanRun.created_at.label("created_at"),
            func.row_number()
            .over(partition_by=ScanRun.service_id, order_by=desc(ScanRun.created_at))
            .label("rn"),
        )
        .where(ScanRun.workspace_id == ctx.workspace_id, ScanRun.deleted_at.is_(None))
        .subquery()
    )
    latest_rows = (
        await db.execute(
            select(
                ranked_runs.c.service_id,
                ranked_runs.c.gate_decision,
                ranked_runs.c.created_at,
            ).where(ranked_runs.c.rn == 1)
        )
    ).all()
    latest_by_svc: dict[str, tuple[str | None, Any]] = {
        str(r.service_id): (r.gate_decision, r.created_at) for r in latest_rows
    }

    items = []
    for svc in services:
        open_cnt, kev_cnt = counts_by_svc.get(str(svc.id), (0, 0))
        last_run = latest_by_svc.get(str(svc.id))
        items.append(
            _serialize_service(
                svc,
                open_findings_count=open_cnt,
                open_kev_count=kev_cnt,
                last_scan_verdict=last_run[0] if last_run else None,
                last_scan_at=(
                    last_run[1].isoformat() if last_run and last_run[1] else None
                ),
            )
        )
    return {"items": items}


@router.post("/services", status_code=201)
async def create_service(
    req: ServiceCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.POLICIES_WRITE)),
) -> dict[str, Any]:
    clean_name = req.name.strip()
    target_slug = _slugify(clean_name)
    await enforce_service_quota(db, ctx.workspace_id)
    existing_services = (
        await db.execute(
            select(Service).where(
                Service.workspace_id == ctx.workspace_id,
                Service.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    for ex in existing_services:
        if ex.name.strip().lower() == clean_name.lower() or _slugify(ex.name) == target_slug:
            raise HTTPException(status_code=409, detail="Service with this name or slug already exists")

    now = utcnow()
    svc = Service(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        name=clean_name,
        exposure=req.exposure_tier,
        repo_url=req.repo_url.strip() if req.repo_url else None,
        default_branch=req.default_branch.strip() or "main",
        owner_team=req.owner_team.strip() if req.owner_team else None,
        created_at=now,
        updated_at=now,
    )
    db.add(svc)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="service_created",
        resource_type="service",
        resource_id=svc.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"name": svc.name, "slug": target_slug, "exposure_tier": svc.exposure},
    )
    await emit_many(
        db,
        [
            {
                "workspace_id": ctx.workspace_id,
                "event_type": "service.created",
                "resource_type": "service",
                "resource_id": svc.id,
                "payload": {"id": svc.id, "name": svc.name, "exposure_tier": svc.exposure},
            },
            {
                "workspace_id": ctx.workspace_id,
                "event_type": "overview.changed",
                "resource_type": "overview",
                "resource_id": svc.id,
                "payload": {"reason": "service_created", "service_id": svc.id},
            },
        ],
    )
    await db.commit()
    await db.refresh(svc)
    return _serialize_service(svc)


@router.patch("/services/{service_id}")
async def update_service(
    service_id: str,
    req: ServicePatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.POLICIES_WRITE)),
) -> dict[str, Any]:
    svc = (
        await db.execute(
            select(Service).where(
                Service.id == service_id,
                Service.workspace_id == ctx.workspace_id,
                Service.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if svc is None:
        raise HTTPException(status_code=404, detail="Service not found")

    updates = req.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        clean_name = updates["name"].strip()
        target_slug = _slugify(clean_name)
        others = (
            await db.execute(
                select(Service).where(
                    Service.workspace_id == ctx.workspace_id,
                    Service.id != service_id,
                    Service.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        for other in others:
            if other.name.strip().lower() == clean_name.lower() or _slugify(other.name) == target_slug:
                raise HTTPException(status_code=409, detail="Service with this name or slug already exists")
        svc.name = clean_name
    if "exposure_tier" in updates and updates["exposure_tier"] is not None:
        svc.exposure = updates["exposure_tier"]
    if "repo_url" in updates:
        svc.repo_url = updates["repo_url"].strip() if updates["repo_url"] else None
    if "default_branch" in updates and updates["default_branch"] is not None:
        svc.default_branch = updates["default_branch"].strip() or "main"
    if "owner_team" in updates:
        svc.owner_team = updates["owner_team"].strip() if updates["owner_team"] else None

    svc.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="service_updated",
        resource_type="service",
        resource_id=svc.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"fields": sorted(updates.keys()), "exposure_tier": svc.exposure},
    )
    await emit_many(
        db,
        [
            {
                "workspace_id": ctx.workspace_id,
                "event_type": "service.updated",
                "resource_type": "service",
                "resource_id": svc.id,
                "payload": {"id": svc.id, "name": svc.name, "exposure_tier": svc.exposure},
            },
            {
                "workspace_id": ctx.workspace_id,
                "event_type": "overview.changed",
                "resource_type": "overview",
                "resource_id": svc.id,
                "payload": {"reason": "service_updated", "service_id": svc.id},
            },
        ],
    )
    await db.commit()
    await db.refresh(svc)
    return _serialize_service(svc)


@router.get("/services/{service_id}/deletion-impact")
async def get_service_deletion_impact(
    service_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    svc = (
        await db.execute(
            select(Service).where(
                Service.id == service_id,
                Service.workspace_id == ctx.workspace_id,
                Service.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if svc is None:
        raise HTTPException(status_code=404, detail="Service not found")
    counts = await deletion_impact(db, workspace_id=ctx.workspace_id, service_id=service_id)
    return {
        "service_id": service_id,
        "name": svc.name,
        "counts": counts,
        "safe_to_purge": sum(counts.values()) == 0,
        "note": "Archive keeps history; purge is only allowed after the 30 day grace window.",
    }


@router.delete("/services/{service_id}")
async def archive_service(
    service_id: str,
    reason: str | None = Query(default=None, max_length=500),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    result = await archive_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type="service",
        ids=[service_id],
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        reason=reason,
    )
    if result["count"] == 0 and service_id in result["missing"]:
        raise HTTPException(status_code=404, detail="Service not found")
    if result["count"] > 0:
        await emit_many(
            db,
            [
                {
                    "workspace_id": ctx.workspace_id,
                    "event_type": "service.updated",
                    "resource_type": "service",
                    "resource_id": service_id,
                    "payload": {"id": service_id, "archived": True},
                },
                {
                    "workspace_id": ctx.workspace_id,
                    "event_type": "overview.changed",
                    "resource_type": "overview",
                    "resource_id": service_id,
                    "payload": {"reason": "service_archived", "service_id": service_id},
                },
            ],
        )
        await db.commit()
    return {"status": "archived", "service_id": service_id, **result}
