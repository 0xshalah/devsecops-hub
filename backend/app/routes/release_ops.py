"""Release deployment audit, promotion guard, and one-command rollback routes (R3)."""

from __future__ import annotations

from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.models.domain import DeploymentRecord
from app.services.audit_service import append_audit_log
from app.services.settings_service import utcnow

router = APIRouter(prefix="/api/v1/platform", tags=["release"])

DeployEnv = Literal["staging", "production"]


class DeploymentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: DeployEnv
    action: Literal["deploy", "promote"] = "deploy"
    git_sha: str = Field(min_length=7, max_length=64)
    image_digest: str | None = Field(default=None, max_length=128)
    smoke_passed: bool = True
    duration_seconds: float = Field(default=0.0, ge=0.0, le=86400.0)
    notes: str | None = Field(default=None, max_length=500)


class DeploymentRollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: DeployEnv
    target_git_sha: str | None = Field(default=None, min_length=7, max_length=64)
    smoke_passed: bool = True
    duration_seconds: float = Field(default=0.0, ge=0.0, le=86400.0)
    notes: str | None = Field(default=None, max_length=500)


def _serialize_deployment(row: DeploymentRecord) -> dict[str, Any]:
    return {
        "id": row.id,
        "workspace_id": row.workspace_id,
        "environment": row.environment,
        "git_sha": row.git_sha,
        "image_digest": row.image_digest,
        "action": row.action,
        "status": row.status,
        "smoke_passed": row.smoke_passed,
        "duration_seconds": round(float(row.duration_seconds), 3),
        "previous_deployment_id": row.previous_deployment_id,
        "actor_id": row.actor_id,
        "actor_email": row.actor_email,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/deployments")
async def list_deployments(
    environment: DeployEnv | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.AUDIT_READ)),
) -> dict[str, Any]:
    stmt = (
        select(DeploymentRecord)
        .where(DeploymentRecord.workspace_id == ctx.workspace_id)
        .order_by(desc(DeploymentRecord.created_at))
        .limit(limit)
    )
    if environment:
        stmt = stmt.where(DeploymentRecord.environment == environment)
    rows = list((await db.execute(stmt)).scalars().all())
    active_by_env: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.environment not in active_by_env and row.status in {"succeeded", "rolled_back"}:
            active_by_env[row.environment] = _serialize_deployment(row)
    return {
        "items": [_serialize_deployment(r) for r in rows],
        "active_by_environment": active_by_env,
    }


@router.post("/deployments", status_code=201)
async def create_deployment(
    req: DeploymentCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    cleaned_sha = req.git_sha.strip().lower()
    if req.action == "promote" and req.environment == "production":
        staged = (
            await db.execute(
                select(DeploymentRecord).where(
                    DeploymentRecord.workspace_id == ctx.workspace_id,
                    DeploymentRecord.environment == "staging",
                    DeploymentRecord.git_sha == cleaned_sha,
                    DeploymentRecord.smoke_passed.is_(True),
                    DeploymentRecord.status.in_(["succeeded", "rolled_back"]),
                )
            )
        ).scalars().first()
        if staged is None:
            raise HTTPException(
                status_code=409,
                detail="Cannot promote to production before this git_sha passes staging smoke verification",
            )

    row = DeploymentRecord(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        environment=req.environment,
        git_sha=cleaned_sha,
        image_digest=req.image_digest.strip() if req.image_digest else None,
        action=req.action,
        status="succeeded" if req.smoke_passed else "failed",
        smoke_passed=req.smoke_passed,
        duration_seconds=req.duration_seconds,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        notes=req.notes.strip() if req.notes else None,
        created_at=utcnow(),
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action=f"release.{req.action}",
        resource_type="deployment_record",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={
            "environment": row.environment,
            "git_sha": row.git_sha,
            "status": row.status,
            "smoke_passed": row.smoke_passed,
            "duration_seconds": row.duration_seconds,
        },
    )
    await db.commit()
    await db.refresh(row)
    return _serialize_deployment(row)


@router.post("/deployments/rollback")
async def rollback_deployment(
    req: DeploymentRollbackRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.SETTINGS_WRITE_SECURITY)),
) -> dict[str, Any]:
    history = list(
        (
            await db.execute(
                select(DeploymentRecord)
                .where(
                    DeploymentRecord.workspace_id == ctx.workspace_id,
                    DeploymentRecord.environment == req.environment,
                    DeploymentRecord.status.in_(["succeeded", "rolled_back"]),
                )
                .order_by(desc(DeploymentRecord.created_at))
                .limit(25)
            )
        )
        .scalars()
        .all()
    )
    if not history:
        raise HTTPException(status_code=404, detail="No deployment history available for rollback")

    current_sha = history[0].git_sha
    target_row: DeploymentRecord | None = None
    if req.target_git_sha:
        wanted = req.target_git_sha.strip().lower()
        target_row = next((r for r in history if r.git_sha == wanted), None)
    else:
        target_row = next((r for r in history[1:] if r.git_sha != current_sha), None)

    if target_row is None:
        raise HTTPException(status_code=409, detail="No previous known-good release found to roll back to")

    row = DeploymentRecord(
        id=str(uuid4()),
        workspace_id=ctx.workspace_id,
        environment=req.environment,
        git_sha=target_row.git_sha,
        image_digest=target_row.image_digest,
        action="rollback",
        status="rolled_back" if req.smoke_passed else "failed",
        smoke_passed=req.smoke_passed,
        duration_seconds=req.duration_seconds,
        previous_deployment_id=target_row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        notes=req.notes.strip() if req.notes else f"Rolled back from {current_sha[:12]}",
        created_at=utcnow(),
    )
    db.add(row)
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="release.rollback",
        resource_type="deployment_record",
        resource_id=row.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={
            "environment": row.environment,
            "from_sha": current_sha,
            "to_sha": row.git_sha,
            "previous_deployment_id": target_row.id,
            "smoke_passed": row.smoke_passed,
            "duration_seconds": row.duration_seconds,
        },
    )
    await db.commit()
    await db.refresh(row)
    return _serialize_deployment(row)
