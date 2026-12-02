"""Hybrid Jenkins API: target listing, ordered triggering, and service bindings."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete as sql_delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import (
    Permission,
    get_context_permissions,
    require_any_permission,
    require_permission,
)
from app.models.domain import CIBuildTrigger, CIConnection, Service, ServiceCITarget
from app.services.audit_service import append_audit_log
from app.services.jenkins_router import (
    list_jenkins_targets,
    target_payload,
    trigger_jenkins,
)

router = APIRouter(prefix="/api/v1", tags=["ci"])

_PARAMETER_KEY_MAX = 64
_PARAMETER_VALUE_MAX = 200
_MAX_PARAMETERS = 8


class CITriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: str | None = Field(default=None, max_length=64)
    connector_id: str | None = Field(default=None, max_length=64)
    job_name: str | None = Field(default=None, max_length=200)
    strategy: Literal["auto", "explicit"] = "auto"
    force: bool = False
    parameters: dict[str, str] | None = None

    @field_validator("parameters")
    @classmethod
    def _validate_parameters(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        if len(value) > _MAX_PARAMETERS:
            raise ValueError(f"At most {_MAX_PARAMETERS} Jenkins parameters are allowed")
        import re

        pattern = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
        for key, item in value.items():
            if not pattern.fullmatch(key):
                raise ValueError(f"Invalid Jenkins parameter name: {key}")
            if not isinstance(item, str) or len(item) > _PARAMETER_VALUE_MAX:
                raise ValueError(f"Invalid value for Jenkins parameter {key}")
        return value


class ServiceCITargetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    connector_id: str = Field(min_length=1, max_length=64)
    job_name: str = Field(min_length=1, max_length=200)
    priority: int = Field(default=100, ge=0, le=10000)


def _require_operator_or_service_scan(ctx: AuthContext, req: CITriggerRequest) -> None:
    granted = get_context_permissions(ctx)
    if Permission.CONNECTORS_OPERATE in granted:
        return
    if not req.service_id or req.connector_id or req.job_name or req.strategy != "auto":
        raise HTTPException(
            status_code=403,
            detail="A developer may only trigger the configured target for a service",
        )


async def _get_service_or_404(db: AsyncSession, workspace_id: str, service_id: str) -> Service:
    row = (
        await db.execute(
            select(Service).where(
                Service.id == service_id, Service.workspace_id == workspace_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return row


async def _get_jenkins_or_404(db: AsyncSession, workspace_id: str, connector_id: str) -> CIConnection:
    row = (
        await db.execute(
            select(CIConnection).where(
                CIConnection.id == connector_id,
                CIConnection.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Connector not found")
    if row.provider != "jenkins":
        raise HTTPException(status_code=400, detail="Only Jenkins connectors can be CI targets")
    return row


@router.post("/ci/trigger")
async def trigger_ci_build(
    req: CITriggerRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.SCANS_TRIGGER, Permission.CONNECTORS_OPERATE)
    ),
) -> Any:
    _require_operator_or_service_scan(ctx, req)
    service = None
    if req.service_id:
        service = await _get_service_or_404(db, ctx.workspace_id, req.service_id)
    if req.connector_id:
        await _get_jenkins_or_404(db, ctx.workspace_id, req.connector_id)

    if Permission.CONNECTORS_OPERATE not in get_context_permissions(ctx) and req.parameters:
        if set(req.parameters) - {"SERVICE_NAME", "BRANCH"}:
            raise HTTPException(status_code=403, detail="A developer may only send scan metadata")
        if req.parameters.get("SERVICE_NAME") not in (None, service.name if service else None):
            raise HTTPException(status_code=403, detail="SERVICE_NAME must match the requested service")

    result = await trigger_jenkins(
        db,
        workspace_id=ctx.workspace_id,
        service_id=req.service_id,
        connector_id=req.connector_id if req.strategy == "explicit" else None,
        job_name=req.job_name,
        parameters=req.parameters,
        force=req.force,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
    if result["status"] == "queued":
        return JSONResponse(status_code=202, content=result)
    return JSONResponse(status_code=502, content=result)


@router.get("/ci/targets")
async def get_ci_targets(
    service_id: str | None = Query(default=None, max_length=64),
    connector_id: str | None = Query(default=None, max_length=64),
    job_name: str | None = Query(default=None, max_length=200),
    force: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.CONNECTORS_READ, Permission.SCANS_READ)
    ),
) -> dict[str, Any]:
    if service_id:
        await _get_service_or_404(db, ctx.workspace_id, service_id)
    targets = await list_jenkins_targets(
        db,
        workspace_id=ctx.workspace_id,
        service_id=service_id,
        connector_id=connector_id,
        job_name=job_name,
        force=force,
    )
    bindings = list(
        (
            await db.execute(
                select(ServiceCITarget)
                .where(ServiceCITarget.workspace_id == ctx.workspace_id)
                .order_by(ServiceCITarget.priority.asc(), ServiceCITarget.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [target_payload(target) for target in targets],
        "bindings": [
            {
                "service_id": binding.service_id,
                "connector_id": binding.connector_id,
                "job_name": binding.job_name,
                "priority": binding.priority,
            }
            for binding in bindings
        ],
    }


@router.get("/ci/triggers")
async def get_ci_triggers(
    limit: int = Query(default=5, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(
        require_any_permission(Permission.CONNECTORS_READ, Permission.SCANS_READ)
    ),
) -> dict[str, Any]:
    rows = list(
        (
            await db.execute(
                select(CIBuildTrigger)
                .where(CIBuildTrigger.workspace_id == ctx.workspace_id)
                .order_by(CIBuildTrigger.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "id": row.id,
                "service_id": row.service_id,
                "connector_id": row.connector_id,
                "job_name": row.job_name,
                "status": row.status,
                "queue_url": row.queue_url,
                "attempts": row.attempts_json,
                "error": row.error_sanitized,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }


@router.put("/services/{service_id}/ci-target")
async def bind_service_ci_target(
    service_id: str,
    req: ServiceCITargetRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    await _get_service_or_404(db, ctx.workspace_id, service_id)
    await _get_jenkins_or_404(db, ctx.workspace_id, req.connector_id)

    binding = (
        await db.execute(
            select(ServiceCITarget).where(
                ServiceCITarget.workspace_id == ctx.workspace_id,
                ServiceCITarget.service_id == service_id,
                ServiceCITarget.connector_id == req.connector_id,
            )
        )
    ).scalar_one_or_none()
    if binding is None:
        binding = ServiceCITarget(
            workspace_id=ctx.workspace_id,
            service_id=service_id,
            connector_id=req.connector_id,
            job_name=req.job_name.strip(),
            priority=req.priority,
        )
        db.add(binding)
    else:
        binding.job_name = req.job_name.strip()
        binding.priority = req.priority
    await db.flush()

    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="ci.target_bound",
        resource_type="service_ci_target",
        resource_id=binding.id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={
            "service_id": service_id,
            "connector_id": req.connector_id,
            "job_name": binding.job_name,
            "priority": binding.priority,
        },
    )
    await db.commit()
    await db.refresh(binding)
    return {
        "id": binding.id,
        "service_id": binding.service_id,
        "connector_id": binding.connector_id,
        "job_name": binding.job_name,
        "priority": binding.priority,
    }


@router.delete("/services/{service_id}/ci-target")
async def unbind_service_ci_target(
    service_id: str,
    connector_id: str = Query(min_length=1, max_length=64),
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    await _get_service_or_404(db, ctx.workspace_id, service_id)
    result = await db.execute(
        sql_delete(ServiceCITarget).where(
            ServiceCITarget.workspace_id == ctx.workspace_id,
            ServiceCITarget.service_id == service_id,
            ServiceCITarget.connector_id == connector_id,
        )
    )
    append_audit_log(
        db,
        workspace_id=ctx.workspace_id,
        action="ci.target_unbound",
        resource_type="service_ci_target",
        resource_id=service_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"service_id": service_id, "connector_id": connector_id},
    )
    await db.commit()
    return {"status": "deleted", "removed": result.rowcount or 0}
