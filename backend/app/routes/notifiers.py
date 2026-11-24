from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthContext
from app.core.database import get_db
from app.core.rbac import Permission, require_permission
from app.services.notification_service import (
    create_channel_db,
    delete_channel_db,
    list_channels_db,
    send_test_alert_db,
    update_channel_db,
)

router = APIRouter(prefix="/api/v1", tags=["notifiers"])


class RoutingRulesPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on_policy_fail: bool = True
    on_kev_detected: bool = True
    on_sla_breach: bool = False
    min_severity: Literal["low", "medium", "high", "critical"] = "high"
    cooldown_minutes: int = Field(default=15, ge=0, le=1440)


class NotifierCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["slack", "discord", "whatsapp"]
    name: str = Field(min_length=1, max_length=100)
    is_enabled: bool = True
    config: dict[str, Any]
    routing_rules: RoutingRulesPayload = Field(default_factory=RoutingRulesPayload)


class NotifierPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_enabled: bool | None = None
    config: dict[str, Any] | None = None
    routing_rules: RoutingRulesPayload | None = None


@router.get("/notifiers")
async def list_notifiers(
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    return {"items": await list_channels_db(db, ctx.workspace_id)}


@router.post("/notifiers", status_code=201)
async def create_notifier(
    req: NotifierCreateRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    return await create_channel_db(
        db,
        workspace_id=ctx.workspace_id,
        provider=req.provider,
        name=req.name,
        is_enabled=req.is_enabled,
        config=req.config,
        routing_rules=req.routing_rules.model_dump(),
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.patch("/notifiers/{channel_id}")
async def patch_notifier(
    channel_id: str,
    req: NotifierPatchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, Any]:
    updates = req.model_dump(exclude_unset=True)
    if "routing_rules" in updates and req.routing_rules is not None:
        updates["routing_rules"] = req.routing_rules.model_dump()
    return await update_channel_db(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=channel_id,
        updates=updates,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.delete("/notifiers/{channel_id}")
async def delete_notifier(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.CONNECTORS_WRITE)),
) -> dict[str, str]:
    return await delete_channel_db(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=channel_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )


@router.post("/notifiers/{channel_id}/test-alert")
async def test_notifier_alert(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    ctx: AuthContext = Depends(require_permission(Permission.INTEL_SYNC)),
) -> dict[str, Any]:
    return await send_test_alert_db(
        db,
        workspace_id=ctx.workspace_id,
        channel_id=channel_id,
        actor_id=ctx.user.id,
        actor_email=ctx.user.email,
    )
