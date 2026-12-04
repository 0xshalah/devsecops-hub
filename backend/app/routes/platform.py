"""Platform controls: legal holds, entitlements, and usage metering."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import LegalHold
from app.services.audit_service import append_audit_log
from app.services.entitlement_service import (
    get_or_create_entitlement,
    serialize_entitlement,
    usage_snapshot,
)
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1/platform", tags=["platform"])

LegalHoldType = Literal["finding", "scan_run", "sbom", "evidence", "service", "workspace"]
PlanName = Literal["free", "team", "enterprise"]


class LegalHoldCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource_type: LegalHoldType
    resource_id: str | None = Field(default=None, max_length=64)
    reason: str = Field(min_length=3, max_length=500)


class LegalHoldRelease(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)


class EntitlementPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: PlanName | None = None
    max_services: int | None = Field(default=None, ge=1, le=100_000)
    max_findings: int | None = Field(default=None, ge=1, le=100_000_000)
    max_storage_bytes: int | None = Field(default=None, ge=1, le=10**15)
    retention_days: int | None = Field(default=None, ge=1, le=3650)


def _hold_json(row: LegalHold) -> dict[str, Any]:
    return {
        "id": row.id,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "reason": row.reason,
        "created_by": row.created_by,
        "created_by_email": row.created_by_email,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "released_by": row.released_by,
        "released_by_email": row.released_by_email,
        "released_at": row.released_at.isoformat() if row.released_at else None,
        "release_reason": row.release_reason,
    }


@router.get("/legal-holds")
async def list_legal_holds(
    active_only: bool = True,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    stmt = select(LegalHold).where(LegalHold.workspace_id == ctx.workspace_id)
    if active_only:
        stmt = stmt.where(LegalHold.released_at.is_(None))
    rows = (await db.execute(stmt.order_by(desc(LegalHold.created_at)))).scalars().all()
    return {"items": [_hold_json(row) for row in rows]}


@router.post("/legal-holds", status_code=201)
async def create_legal_hold(
    req: LegalHoldCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_PURGE)),
) -> dict[str, Any]:
    if req.resource_type != "workspace" and not req.resource_id:
        raise HTTPException(status_code=422, detail="resource_id is required for non-workspace holds")
    if req.resource_type == "workspace" and req.resource_id:
        raise HTTPException(status_code=422, detail="workspace holds must not set resource_id")

    row = LegalHold(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        resource_type=req.resource_type,
        resource_id=req.resource_id,
        reason=req.reason.strip(),
        created_by=ctx.user.id,
        created_by_email=ctx.user.email,
        created_at=utcnow(),
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="legal_hold.created",
        resource_type="legal_hold",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={
            "hold_type": row.resource_type,
            "hold_resource_id": row.resource_id,
            "reason": row.reason,
        },
    )
    await db.commit()
    await db.refresh(row)
    return _hold_json(row)


@router.post("/legal-holds/{hold_id}/release")
async def release_legal_hold(
    hold_id: str,
    req: LegalHoldRelease,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_PURGE)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(LegalHold).where(
                LegalHold.id == hold_id, LegalHold.workspace_id == ctx.workspace_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Legal hold not found")
    if row.released_at is None:
        row.released_at = utcnow()
        row.released_by = ctx.user.id
        row.released_by_email = ctx.user.email
        row.release_reason = (req.reason or "").strip()[:500] or None
        append_audit_log(
            db,
            workspace_id=ctx.workspace_id,
            action="legal_hold.released",
            resource_type="legal_hold",
            resource_id=row.id,
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
            metadata={"hold_type": row.resource_type, "release_reason": row.release_reason},
        )
        await db.commit()
        await db.refresh(row)
    return _hold_json(row)


@router.get("/entitlements")
async def get_entitlements(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict[str, Any]:
    row = await get_or_create_entitlement(db, ctx.workspace_id, commit=True)
    ent = serialize_entitlement(row)
    ent["usage"] = await usage_snapshot(db, ctx.workspace_id)
    return ent


@router.patch("/entitlements")
async def update_entitlements(
    req: EntitlementPatch,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    row = await get_or_create_entitlement(db, ctx.workspace_id)
    before = serialize_entitlement(row)
    for field, value in req.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="entitlement.updated",
        resource_type="workspace_entitlement",
        resource_id=ctx.workspace_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"before": before, "after": serialize_entitlement(row)},
    )
    await db.commit()
    await db.refresh(row)
    return serialize_entitlement(row)


@router.get("/usage")
async def get_usage(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict[str, Any]:
    row = await get_or_create_entitlement(db, ctx.workspace_id, commit=True)
    return {"plan": row.plan, "limits": serialize_entitlement(row)["limits"], "usage": await usage_snapshot(db, ctx.workspace_id)}
