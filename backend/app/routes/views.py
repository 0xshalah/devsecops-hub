"""Saved views: a named filter combination a user can come back to.

Findings is the first consumer, but `scope` is part of the contract so scan runs and the audit
trail can reuse the same table without a migration later.
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import (
    Permission,
    get_context_permissions,
    require_any_permission,
    require_permission,
)
from app.models.domain import SavedView
from app.services.audit_service import append_audit_log
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1", tags=["views"])

# A view belongs to the list it filters, so the permission that guards the list guards its views
# too: triage for findings, trigger for scan runs, and plain read for the audit trail.
VIEW_READ_PERMISSIONS = (
    Permission.FINDINGS_READ,
    Permission.SCANS_READ,
    Permission.AUDIT_READ,
    Permission.METRICS_READ,
    Permission.POLICIES_READ,
    Permission.RECORDS_DELETE,
    Permission.SBOM_READ,
)
VIEW_WRITE_PERMISSIONS: dict[str, Permission] = {
    "findings": Permission.FINDINGS_TRIAGE_FIX,
    "scan_runs": Permission.SCANS_TRIGGER,
    "audit_logs": Permission.AUDIT_READ,
    "services": Permission.POLICIES_WRITE,
    "policies": Permission.POLICIES_WRITE,
    "trash": Permission.RECORDS_DELETE,
    "supply_chain": Permission.SBOM_WRITE,
}


def _ensure_scope_writable(ctx: AuthContext, scope: str) -> None:
    required = VIEW_WRITE_PERMISSIONS.get(scope)
    if required is None or required not in get_context_permissions(ctx):
        raise HTTPException(status_code=403, detail="Forbidden")



class ViewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    scope: Literal["findings", "scan_runs", "audit_logs", "services", "policies", "trash", "supply_chain"] = "findings"
    query: dict[str, Any] = Field(default_factory=dict)
    is_shared: bool = False


def _serialize(row: SavedView, viewer_id: str | None) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "scope": row.scope,
        "query": dict(row.query or {}),
        "is_shared": bool(row.is_shared),
        "is_mine": bool(viewer_id and row.user_id and str(row.user_id) == str(viewer_id)),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/views")
async def list_views(
    scope: Literal["findings", "scan_runs", "audit_logs", "services", "policies", "trash", "supply_chain"] = Query(default="findings"),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_any_permission(*VIEW_READ_PERMISSIONS)),
) -> dict[str, Any]:
    viewer_id = str(ctx.user.id)
    stmt = (
        select(SavedView)
        .where(
            SavedView.workspace_id == ctx.workspace_id,
            SavedView.scope == scope,
            SavedView.deleted_at.is_(None),
            or_(SavedView.user_id == viewer_id, SavedView.is_shared.is_(True)),
        )
        .order_by(SavedView.name.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return {"items": [_serialize(row, viewer_id) for row in rows]}


@router.post("/views", status_code=201)
async def create_view(
    req: ViewCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_any_permission(*VIEW_READ_PERMISSIONS)),
) -> dict[str, Any]:
    _ensure_scope_writable(ctx, req.scope)
    existing = (
        await db.execute(
            select(SavedView.id).where(
                SavedView.workspace_id == ctx.workspace_id,
                SavedView.scope == req.scope,
                func.lower(SavedView.name) == req.name.strip().lower(),
            )
        )
    ).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="A view with that name already exists")

    row = SavedView(
        workspace_id=ctx.workspace_id,
        user_id=str(ctx.user.id),
        name=req.name.strip(),
        scope=req.scope,
        query=req.query,
        is_shared=req.is_shared,
    )
    db.add(row)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="A view with that name already exists") from None

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="view.created",
        resource_type="saved_view",
        resource_id=row.id,
        actor_id=str(ctx.user.id),
        actor_email=ctx.user.email,
        metadata={"name": row.name, "scope": row.scope},
    )
    await db.commit()
    await db.refresh(row)
    return _serialize(row, str(ctx.user.id))


@router.delete("/views/{view_id}", status_code=204)
async def delete_view(
    view_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_any_permission(*VIEW_READ_PERMISSIONS)),
) -> None:
    viewer_id = str(ctx.user.id)
    row = (
        await db.execute(
            select(SavedView).where(
                SavedView.workspace_id == ctx.workspace_id,
                SavedView.id == view_id,
                SavedView.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None or str(row.user_id) != viewer_id:
        # Cross-tenant and other people's views look identical: 404, never 403.
        raise HTTPException(status_code=404, detail="View not found")
    _ensure_scope_writable(ctx, row.scope)

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="view.archived",
        resource_type="saved_view",
        resource_id=view_id,
        actor_id=viewer_id,
        actor_email=ctx.user.email,
        metadata={"name": row.name},
    )
    row.deleted_at = utcnow()
    row.deleted_by = viewer_id
    row.delete_reason = "archived from saved views"
    await db.commit()


__all__ = ["router"]
