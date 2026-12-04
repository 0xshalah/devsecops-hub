"""Workspace entitlements, usage snapshots, and quota guards."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import Finding, ScanRun, Service, WorkspaceEntitlement

DEFAULT_PLAN = "team"
DEFAULT_LIMITS = {
    "max_services": 25,
    "max_findings": 100_000,
    "max_storage_bytes": 5 * 1024**3,
    "retention_days": 90,
}


async def get_or_create_entitlement(
    db: AsyncSession, workspace_id: str, *, commit: bool = False
) -> WorkspaceEntitlement:
    row = (
        await db.execute(
            select(WorkspaceEntitlement).where(WorkspaceEntitlement.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if row is None:
        row = WorkspaceEntitlement(workspace_id=workspace_id, plan=DEFAULT_PLAN, **DEFAULT_LIMITS)
        db.add(row)
        await db.flush()
        if commit:
            await db.commit()
    return row


def serialize_entitlement(row: WorkspaceEntitlement) -> dict[str, Any]:
    return {
        "workspace_id": row.workspace_id,
        "plan": row.plan,
        "limits": {
            "max_services": row.max_services,
            "max_findings": row.max_findings,
            "max_storage_bytes": row.max_storage_bytes,
            "retention_days": row.retention_days,
        },
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def usage_snapshot(db: AsyncSession, workspace_id: str) -> dict[str, Any]:
    active_services = int(
        (
            await db.execute(
                select(func.count()).select_from(Service).where(
                    Service.workspace_id == workspace_id, Service.deleted_at.is_(None)
                )
            )
        ).scalar()
        or 0
    )
    active_findings = int(
        (
            await db.execute(
                select(func.count()).select_from(Finding).where(
                    Finding.workspace_id == workspace_id, Finding.deleted_at.is_(None)
                )
            )
        ).scalar()
        or 0
    )
    scan_runs = int(
        (
            await db.execute(
                select(func.count()).select_from(ScanRun).where(
                    ScanRun.workspace_id == workspace_id, ScanRun.deleted_at.is_(None)
                )
            )
        ).scalar()
        or 0
    )
    storage_bytes = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(ScanRun.sarif_size_bytes), 0)).where(
                    ScanRun.workspace_id == workspace_id, ScanRun.deleted_at.is_(None)
                )
            )
        ).scalar()
        or 0
    )
    return {
        "services": active_services,
        "findings": active_findings,
        "scan_runs": scan_runs,
        "storage_bytes": storage_bytes,
    }


async def enforce_service_quota(db: AsyncSession, workspace_id: str) -> None:
    ent = await get_or_create_entitlement(db, workspace_id)
    usage = await usage_snapshot(db, workspace_id)
    if usage["services"] >= ent.max_services:
        raise HTTPException(
            status_code=409,
            detail=f"Service quota reached ({usage['services']}/{ent.max_services}); upgrade the plan or archive a service",
        )


async def enforce_finding_quota(db: AsyncSession, workspace_id: str) -> None:
    ent = await get_or_create_entitlement(db, workspace_id)
    usage = await usage_snapshot(db, workspace_id)
    if usage["findings"] >= ent.max_findings:
        raise HTTPException(
            status_code=409,
            detail=f"Finding quota reached ({usage['findings']}/{ent.max_findings}); resolve or archive findings before ingesting more",
        )
