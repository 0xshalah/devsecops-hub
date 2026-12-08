"""Workspace runtime feature flag management and canary evaluation routes (R4)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import FeatureFlag
from app.services.feature_flag_service import (
    evaluate_flag_row,
    normalize_flag_key,
    serialize_flag,
    upsert_feature_flag,
)

router = APIRouter(prefix="/api/v1/platform/feature-flags", tags=["release"])


class FeatureFlagUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    rollout_percentage: int = Field(default=0, ge=0, le=100)
    description: str | None = Field(default=None, max_length=300)


@router.get("")
async def list_feature_flags(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(FeatureFlag)
            .where(FeatureFlag.workspace_id == ctx.workspace_id)
            .order_by(FeatureFlag.flag_key.asc())
        )
    ).scalars().all()
    return {"items": [serialize_flag(r) for r in rows]}


@router.put("/{flag_key}")
async def put_feature_flag(
    flag_key: str,
    req: FeatureFlagUpsertRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    row = await upsert_feature_flag(
        db,
        workspace_id=ctx.workspace_id,
        flag_key=flag_key,
        enabled=req.enabled,
        rollout_percentage=req.rollout_percentage,
        description=req.description,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    return serialize_flag(row)


@router.get("/{flag_key}/evaluate")
async def evaluate_feature_flag(
    flag_key: str,
    subject_id: str | None = Query(default=None, max_length=128),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    cleaned = normalize_flag_key(flag_key)
    row = (
        await db.execute(
            select(FeatureFlag).where(
                FeatureFlag.workspace_id == ctx.workspace_id,
                FeatureFlag.flag_key == cleaned,
            )
        )
    ).scalar_one_or_none()
    return evaluate_flag_row(
        row,
        workspace_id=ctx.workspace_id,
        flag_key=cleaned,
        subject_id=(subject_id or ctx.user.id).strip(),
    )


@router.get("/{flag_key}/canary-probe")
async def canary_probe(
    flag_key: str,
    subject_id: str | None = Query(default=None, max_length=128),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_READ)),
) -> dict[str, Any]:
    """API-enforced canary endpoint: fails closed (403) when flag is inactive for the subject."""
    cleaned = normalize_flag_key(flag_key)
    row = (
        await db.execute(
            select(FeatureFlag).where(
                FeatureFlag.workspace_id == ctx.workspace_id,
                FeatureFlag.flag_key == cleaned,
            )
        )
    ).scalar_one_or_none()
    decision = evaluate_flag_row(
        row,
        workspace_id=ctx.workspace_id,
        flag_key=cleaned,
        subject_id=(subject_id or ctx.user.id).strip(),
    )
    if not decision["active"]:
        raise HTTPException(
            status_code=403,
            detail=f"Feature flag '{cleaned}' is not enabled for this subject",
        )
    return {"status": "enabled", **decision}
