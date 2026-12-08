"""Workspace custom roles and ABAC permission management."""

from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import (
    CUSTOM_ROLE_GRANTABLE_PERMISSIONS,
    OWNER_ONLY_PERMISSIONS,
    Permission,
    ROLE_PERMISSIONS,
    require_permission,
    validate_custom_role_permissions,
)
from app.models.domain import CustomRole, WorkspaceMembership
from app.services.audit_service import append_audit_log
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1", tags=["roles"])

_SLUG_RE = re.compile(r"^[a-z][a-z0-9_-]{1,47}$")
_RESERVED_SLUGS = frozenset({"owner", "appsec", "developer", "auditor", "mcp_token", "system"})


class CustomRoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=400)
    permissions: list[str] = Field(min_length=1, max_length=50)
    conditions: dict[str, Any] = Field(default_factory=dict)


class CustomRolePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=400)
    permissions: list[str] | None = Field(default=None, min_length=1, max_length=50)
    conditions: dict[str, Any] | None = None


def _serialize_role(row: CustomRole) -> dict[str, Any]:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "slug": row.slug,
        "role_key": f"custom:{row.slug}",
        "name": row.name,
        "description": row.description,
        "permissions": sorted(str(p) for p in (row.permissions_json or [])),
        "conditions": row.conditions_json or {},
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _validate_and_normalize_permissions(raw_perms: list[str]) -> list[str]:
    valid, unknown, forbidden = validate_custom_role_permissions(raw_perms)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown permissions: {', '.join(unknown)}",
        )
    if forbidden:
        raise HTTPException(
            status_code=403,
            detail=f"Owner-only permissions cannot be granted to a custom role: {', '.join(forbidden)}",
        )
    if not valid:
        raise HTTPException(status_code=422, detail="At least one valid permission is required")
    return valid


@router.get("/roles")
async def list_roles(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_READ)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(CustomRole)
            .where(CustomRole.workspace_id == ctx.workspace_id)
            .order_by(desc(CustomRole.created_at))
        )
    ).scalars().all()
    builtin = [
        {"role_key": role.value, "permissions": sorted(p.value for p in perms)}
        for role, perms in ROLE_PERMISSIONS.items()
    ]
    return {
        "builtin_roles": builtin,
        "custom_roles": [_serialize_role(r) for r in rows],
        "grantable_permissions": sorted(p.value for p in CUSTOM_ROLE_GRANTABLE_PERMISSIONS),
        "owner_only_permissions": sorted(p.value for p in OWNER_ONLY_PERMISSIONS),
    }


@router.post("/roles", status_code=201)
async def create_custom_role(
    req: CustomRoleCreate,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_WRITE)),
) -> dict[str, Any]:
    slug = req.slug.strip().lower()
    if not _SLUG_RE.fullmatch(slug) or slug in _RESERVED_SLUGS:
        raise HTTPException(status_code=422, detail="Invalid or reserved custom role slug")
    perms = _validate_and_normalize_permissions(req.permissions)
    exists = (
        await db.execute(
            select(CustomRole.id).where(
                CustomRole.workspace_id == ctx.workspace_id,
                CustomRole.slug == slug,
            )
        )
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=409, detail="Custom role slug already exists in this workspace")

    now = utcnow()
    row = CustomRole(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        slug=slug,
        name=req.name.strip(),
        description=(req.description or "").strip() or None,
        permissions_json=perms,
        conditions_json=dict(req.conditions or {}),
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="custom_role.created",
        resource_type="custom_role",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"slug": slug, "permissions": perms, "conditions": row.conditions_json},
    )
    await db.commit()
    await db.refresh(row)
    return _serialize_role(row)


@router.get("/roles/{role_id}")
async def get_custom_role(
    role_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_READ)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(CustomRole).where(
                CustomRole.id == role_id,
                CustomRole.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Custom role not found")
    return _serialize_role(row)


@router.patch("/roles/{role_id}")
async def update_custom_role(
    role_id: str,
    req: CustomRolePatch,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_WRITE)),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(CustomRole).where(
                CustomRole.id == role_id,
                CustomRole.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Custom role not found")
    before = _serialize_role(row)
    if req.name is not None:
        row.name = req.name.strip()
    if req.description is not None:
        row.description = req.description.strip() or None
    if req.permissions is not None:
        row.permissions_json = _validate_and_normalize_permissions(req.permissions)
    if req.conditions is not None:
        row.conditions_json = dict(req.conditions)
    row.updated_at = utcnow()
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="custom_role.updated",
        resource_type="custom_role",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"before": before["permissions"], "after": row.permissions_json},
    )
    await db.commit()
    await db.refresh(row)
    return _serialize_role(row)


@router.delete("/roles/{role_id}")
async def delete_custom_role(
    role_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.MEMBERS_WRITE)),
) -> dict[str, str]:
    row = (
        await db.execute(
            select(CustomRole).where(
                CustomRole.id == role_id,
                CustomRole.workspace_id == ctx.workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Custom role not found")
    role_key = f"custom:{row.slug}"
    assigned = int(
        (
            await db.execute(
                select(func.count(WorkspaceMembership.id)).where(
                    WorkspaceMembership.workspace_id == ctx.workspace_id,
                    WorkspaceMembership.role == role_key,
                )
            )
        ).scalar_one()
        or 0
    )
    if assigned > 0:
        raise HTTPException(
            status_code=409,
            detail="Reassign members using this custom role before deleting it",
        )
    await db.delete(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="custom_role.deleted",
        resource_type="custom_role",
        resource_id=role_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"slug": row.slug},
    )
    await db.commit()
    return {"status": "deleted", "id": role_id}
