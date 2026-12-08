"""DSAR export and deletion certificate API routes."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, ensure_permission, require_permission
from app.services.dsar_service import (
    delete_tenant_dsar,
    delete_user_dsar,
    export_tenant_dsar,
    export_user_dsar,
)
from app.services.mfa_service import require_step_up_if_mfa_enabled

router = APIRouter(prefix="/api/v1/platform/dsar", tags=["dsar"])


class DSARExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Literal["user", "tenant"] = "user"
    subject_user_id: str | None = Field(default=None, max_length=64)


class DSARDeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Literal["user", "tenant"] = "user"
    subject_user_id: str | None = Field(default=None, max_length=64)
    confirm_workspace_slug: str | None = Field(default=None, max_length=100)
    reason: str = Field(min_length=3, max_length=500)


@router.post("/export")
async def dsar_export(
    req: DSARExportRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUTH_SESSION)),
) -> dict[str, Any]:
    if req.scope == "tenant":
        ensure_permission(ctx, Permission.RECORDS_PURGE)
        return await export_tenant_dsar(
            db, workspace_id=ctx.workspace_id, actor_id=ctx.user.id, actor_email=ctx.user.email
        )
    target_uid = (req.subject_user_id or ctx.user.id).strip()
    if target_uid != ctx.user.id:
        ensure_permission(ctx, Permission.AUDIT_READ)
    return await export_user_dsar(
        db,
        workspace_id=ctx.workspace_id,
        subject_user_id=target_uid,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.post("/delete")
async def dsar_delete(
    req: DSARDeleteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.RECORDS_PURGE)),
) -> dict[str, Any]:
    await require_step_up_if_mfa_enabled(request, db, ctx)
    if req.scope == "tenant":
        return await delete_tenant_dsar(
            db,
            workspace_id=ctx.workspace_id,
            confirm_workspace_slug=req.confirm_workspace_slug,
            reason=req.reason.strip(),
            actor_id=ctx.user.id,
            actor_email=ctx.user.email,
        )
    if not req.subject_user_id:
        raise HTTPException(status_code=422, detail="subject_user_id is required for user DSAR deletion")
    return await delete_user_dsar(
        db,
        workspace_id=ctx.workspace_id,
        subject_user_id=req.subject_user_id.strip(),
        reason=req.reason.strip(),
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
