"""Generic archive, restore, purge, and Trash API."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_any_permission, require_permission
from app.services.automation_service import approval_required, consume_approval
from app.services.mfa_service import require_step_up_if_mfa_enabled
from app.services.records_service import (
    GRACE_DAYS,
    archive_records,
    purge_expired,
    purge_records,
    resolve_type,
    restore_records,
    trash_snapshot,
)

router = APIRouter(prefix="/api/v1", tags=["records"])


class BulkArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(min_length=1, max_length=32)
    ids: list[str] = Field(min_length=1, max_length=200)
    reason: str | None = Field(default=None, max_length=500)


class BulkRestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(min_length=1, max_length=32)
    ids: list[str] = Field(min_length=1, max_length=200)


class BulkPurgeRequest(BulkRestoreRequest):
    force: bool = False


def _validate_type(name: str) -> str:
    try:
        resolve_type(name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return name


@router.delete("/records/{record_type}/{record_id}")
async def archive_record(
    record_type: str,
    record_id: str,
    reason: str | None = Query(default=None, max_length=500),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    _validate_type(record_type)
    result = await archive_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type=record_type,
        ids=[record_id],
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        reason=reason,
    )
    if result["count"] == 0 and record_id in result["missing"]:
        raise HTTPException(status_code=404, detail="Record not found")
    return {"status": "archived", **result, "id": record_id}


@router.post("/records/bulk-archive")
async def bulk_archive(
    req: BulkArchiveRequest,
    approval_id: str | None = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    _validate_type(req.type)
    action = "records.bulk_archive"
    if await approval_required(db, workspace_id=ctx.workspace_id, action=action):
        if not approval_id:
            raise HTTPException(status_code=409, detail="Approval is required for this action")
        if not await consume_approval(
            db, workspace_id=ctx.workspace_id, approval_id=approval_id, action=action
        ):
            raise HTTPException(status_code=409, detail="Approval is not valid or already used")
    return await archive_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type=req.type,
        ids=req.ids,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        reason=req.reason,
    )


@router.post("/records/bulk-restore")
async def bulk_restore(
    req: BulkRestoreRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_DELETE)),
) -> dict[str, Any]:
    _validate_type(req.type)
    return await restore_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type=req.type,
        ids=req.ids,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.post("/records/bulk-purge")
async def bulk_purge(
    req: BulkPurgeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_PURGE)),
) -> dict[str, Any]:
    _validate_type(req.type)
    await require_step_up_if_mfa_enabled(request, db, ctx)
    return await purge_records(
        db,
        workspace_id=ctx.workspace_id,
        record_type=req.type,
        ids=req.ids,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        force=req.force,
    )


@router.get("/trash")
async def get_trash(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.RECORDS_DELETE, Permission.AUDIT_READ)
    ),
) -> dict[str, Any]:
    snapshot = await trash_snapshot(db, workspace_id=ctx.workspace_id)
    return {**snapshot, "grace_days": GRACE_DAYS}


@router.post("/trash/purge-expired")
async def purge_expired_records(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_PURGE)),
) -> dict[str, Any]:
    purged = await purge_expired(db, workspace_id=ctx.workspace_id)
    return {"status": "purged", "purged": purged, "grace_days": GRACE_DAYS}
